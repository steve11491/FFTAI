#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
extract_onnx_subgraph.py — 从 ultralytics 导出的 ONNX 中按模块前缀抽取子图

用途: 把 /model.2 (C3k2) 之类被展平的模块单独抽成一个独立 ONNX,
     便于在 Netron 中单独查看/测试该模块的算子链。

做法:
  1. 圈定: 所有 name 以 <module> 为前缀的节点
  2. 后向闭包: 递归把输入的匿名 Constant 产生者一并带上 (torch 导出常量可能无名)
  3. 边界: 被外部产生的输入张量 → 新图 input; 不被内部消费的输出张量 → 新图 output
  4. 重命名边界张量为 <module>_in / <module>_out, 内部张量保留原名 (Netron 里仍能看到 /model.2/... 谱系)
  5. shape inference + checker; 可选 --verify 用 ReferenceEvaluator 对拍数值

用法:
  python extract_onnx_subgraph.py --onnx weights/best26n_seaships.onnx \
      --module /model.2 --out weights/model2_c3k2_sub.onnx --verify
"""
import argparse
from collections import OrderedDict

import numpy as np
import onnx
from onnx import TensorProto, helper, shape_inference


def extract(onnx_path, module, out_path, trim_last=None):
    m = onnx.load(onnx_path, load_external_data=False)
    g = m.graph
    nodes = list(g.node)

    # ---------- 1. 圈定前缀节点 ----------
    included = [n for n in nodes if n.name and n.name.startswith(module + '/')]
    if not included:
        raise SystemExit(f'没有找到以 {module}/ 开头的节点')
    inc_ids = {id(n) for n in included}

    # ---------- 2. 后向闭包 (支持 QDQ 模型) ----------
    # plumbing 节点 = Q/DQ/Constant, 且其输入链只来自 initializer / graph 输入 / 其他 plumbing
    #   (权重 int8 + scale/zp 的反量化搬运, 必须随子图一起带走)
    # 数据流边界的 Q/DQ (输入来自其他层的计算节点) 不收, 保持为子图边界。
    producer = {}
    for n in nodes:
        for o in n.output:
            if o:
                producer[o] = n
    init_all = {init.name for init in g.initializer}
    graph_ins = {i.name for i in g.input}
    is_qdq = lambda n: n.op_type in ('QuantizeLinear', 'DequantizeLinear')
    plumbing = set()
    changed = True
    while changed:
        changed = False
        for n in nodes:
            if id(n) in plumbing:
                continue
            if not (is_qdq(n) or n.op_type == 'Constant'):
                continue
            ok = True
            for i in n.input:
                if not i or i in init_all or i in graph_ins:
                    continue
                p = producer.get(i)
                if p is None or id(p) not in plumbing:
                    ok = False
                    break
            if ok:
                plumbing.add(id(n))
                changed = True
    # 迭代闭包: (a) included 节点的输入若来自 plumbing/匿名/Constant 节点则收入
    #           (b) 数据输入来自 included 的 Q/DQ 节点收入 (如子图末端的输出反量化)
    changed = True
    while changed:
        changed = False
        for n in list(included):
            for i in n.input:
                if not i:
                    continue
                p = producer.get(i)
                if p is None or id(p) in inc_ids:
                    continue
                if id(p) in plumbing or not p.name or p.op_type == 'Constant':
                    included.append(p)
                    inc_ids.add(id(p))
                    changed = True
        for n in nodes:
            if id(n) in inc_ids or not is_qdq(n):
                continue
            srcs = [producer.get(i) for i in n.input if i and i not in init_all]
            if any(p is not None and id(p) in inc_ids for p in srcs):
                included.append(n)
                inc_ids.add(id(n))
                changed = True

    # 保持原拓扑顺序
    included = [n for n in nodes if id(n) in inc_ids]

    # ---------- 3. 边界分析 ----------
    in_tensors = OrderedDict()
    out_tensors = OrderedDict()
    for n in included:
        for i in n.input:
            if i:
                in_tensors[i] = in_tensors.get(i, 0) + 1
        for o in n.output:
            if o:
                out_tensors[o] = True
    produced = set(out_tensors.keys())
    consumers = {}
    for n in nodes:
        for i in n.input:
            if i:
                consumers[i] = consumers.get(i, 0) + 1

    init_names = {init.name for init in g.initializer}
    # 子图外部输入: 内部消费了、但既不是内部产物也不是 initializer
    boundary_in = [t for t in in_tensors if t not in produced and t not in init_names]
    # 子图输出: 内部产生、但内部不再消费 (或被外部消费)
    boundary_out = [t for t in produced
                    if not any(t in n.input for n in included)]

    if trim_last is not None:
        boundary_out = boundary_out[:trim_last]

    # ---------- 4. 边界重命名 ----------
    rename = {}
    if len(boundary_in) == 1:
        rename[boundary_in[0]] = module.strip('/') + '_in'
    if len(boundary_out) == 1:
        rename[boundary_out[0]] = module.strip('/') + '_out'
    rn = lambda t: rename.get(t, t)

    # value_info (原图推断) 用于新图 input/output 的形状
    orig = shape_inference.infer_shapes(m)
    vi = {v.name: v for v in orig.graph.value_info}
    gi = {v.name: v for v in orig.graph.input}

    def vinfo(t):
        return vi.get(t) or gi.get(t)

    new_inputs = [helper.make_tensor_value_info(rn(t),
                    vinfo(t).type.tensor_type.elem_type,
                    [d.dim_value or d.dim_param for d in vinfo(t).type.tensor_type.shape.dim])
                  for t in boundary_in]
    new_outputs = [helper.make_tensor_value_info(rn(t),
                     vinfo(t).type.tensor_type.elem_type,
                     [d.dim_value or d.dim_param for d in vinfo(t).type.tensor_type.shape.dim])
                   for t in boundary_out]

    # 拷贝节点 (重命名边界张量) + 用到的 initializer
    used_init = {i for n in included for i in n.input if i in init_names}
    new_inits = [onnx.TensorProto() for _ in ()]  # placeholder, 下面逐个 deepcopy
    new_inits = []
    for init in g.initializer:
        if init.name in used_init:
            new_inits.append(init)

    new_nodes = []
    for n in included:
        nn = onnx.NodeProto(); nn.CopyFrom(n)
        for k in range(len(nn.input)):
            nn.input[k] = rn(nn.input[k])
        for k in range(len(nn.output)):
            nn.output[k] = rn(nn.output[k])
        new_nodes.append(nn)

    new_graph = helper.make_graph(new_nodes, f'{module.strip("/")}_subgraph',
                                  new_inputs, new_outputs,
                                  initializer=new_inits)
    new_model = helper.make_model(new_graph, opset_imports=list(m.opset_import))
    new_model.ir_version = m.ir_version
    new_model = shape_inference.infer_shapes(new_model)
    onnx.checker.check_model(new_model)

    onnx.save(new_model, out_path)
    return new_model, included, boundary_in, boundary_out, rename


def verify(original_path, module, sub_path, trim_last=None):
    """对拍: 前缀模型 (/model.0..2) 跑出边界输入 → 子图输出 vs 前缀模型的中间张量"""
    from onnx.reference import ReferenceEvaluator

    m = onnx.load(original_path, load_external_data=False)
    nodes = list(m.graph.node)

    # 前缀模型: module 之前所有层 + module 本身 (若 module=/model.2 则含 model.0,1,2)
    prefix_top = int(module.split('.')[1])
    pre_names = {f'/model.{i}/' for i in range(prefix_top + 1)}
    included = [n for n in nodes if n.name and any(n.name.startswith(p) for p in pre_names)]
    inc_ids = {id(n) for n in included}

    producer = {}
    for n in nodes:
        for o in n.output:
            if o:
                producer[o] = n
    changed = True
    while changed:
        changed = False
        for n in list(included):
            for i in n.input:
                if i and i in producer:
                    p = producer[i]
                    if id(p) not in inc_ids and (not p.name or p.op_type == 'Constant'):
                        included.append(p); inc_ids.add(id(p)); changed = True
    included = [n for n in nodes if id(n) in inc_ids]

    init_names = {init.name for init in m.graph.initializer}
    produced = {o for n in included for o in n.output if o}
    module_produced = {o for n in included
                       if n.name and n.name.startswith(module + '/')
                       for o in n.output if o}
    # module 入口张量: module 节点消费、但既非 module 产物也非 initializer 的第一个张量
    orig_entry = next(i for n in included
                      if n.name and n.name.startswith(module + '/')
                      for i in n.input
                      if i and i not in module_produced and i not in init_names)
    boundary_out = [t for t in produced if not any(t in n.input for n in included)]
    module_out = [t for t in boundary_out if t.startswith(module)][0]

    orig = shape_inference.infer_shapes(m)
    vi = {v.name: v for v in orig.graph.value_info}
    gi = {v.name: v for v in orig.graph.input}

    def dims(t):
        v = vi.get(t) or gi.get(t)
        return [d.dim_value or d.dim_param for d in v.type.tensor_type.shape.dim]

    keep = [orig_entry, module_out]

    used_init = {i for n in included for i in n.input if i}
    new_inits = [init for init in m.graph.initializer if init.name in used_init]
    graph = helper.make_graph(
        included, 'prefix',
        [helper.make_tensor_value_info(m.graph.input[0].name,
         m.graph.input[0].type.tensor_type.elem_type, dims(m.graph.input[0].name))],
        [helper.make_tensor_value_info(t, vi[t].type.tensor_type.elem_type, dims(t)) for t in keep],
        initializer=new_inits)
    pm = helper.make_model(graph, opset_imports=list(m.opset_import))
    pm.ir_version = m.ir_version
    pm = shape_inference.infer_shapes(pm)

    rng = np.random.default_rng(0)
    img_name = m.graph.input[0].name
    img = rng.standard_normal(dims(img_name)).astype(np.float32)
    ref = ReferenceEvaluator(pm)
    vals = ref.run(None, {img_name: img})
    ref_map = dict(zip(keep, vals))
    x = ref_map[orig_entry]
    expect = ref_map[keep[1]]

    sub = onnx.load(sub_path, load_external_data=False)
    sub_ev = ReferenceEvaluator(sub)
    got = sub_ev.run(None, {sub.graph.input[0].name: x})[0]
    ok = np.allclose(got, expect, atol=1e-4, rtol=1e-4)
    diff = float(np.abs(got - expect).max())
    print(f'[verify] 输入 shape {x.shape}  输出 shape {got.shape}')
    print(f'[verify] max|diff| = {diff:.3e}  allclose={ok}')
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--onnx', required=True)
    ap.add_argument('--module', required=True, help='如 /model.2')
    ap.add_argument('--out', required=True)
    ap.add_argument('--trim-last', type=int, default=None,
                    help='只保留前 N 个边界输出 (一般不用)')
    ap.add_argument('--verify', action='store_true')
    args = ap.parse_args()

    model, included, bin_, bout, rename = extract(args.onnx, args.module, args.out, args.trim_last)
    print(f'抽取 {len(included)} 个节点 -> {args.out}')
    print(f'子图输入: {[(t, rename.get(t, t)) for t in bin_]}')
    print(f'子图输出: {[(t, rename.get(t, t)) for t in bout]}')
    print()
    print('--- 算子链 (拓扑序) ---')
    for n in included:
        ins = ', '.join(i.split('/')[-1] if i else '·' for i in n.input)
        outs = ', '.join(o.split('/')[-1] for o in n.output if o)
        print(f'  {n.name:<45} {n.op_type:<12} ({ins}) -> ({outs})')

    if args.verify:
        ok = verify(args.onnx, args.module, args.out)
        print('VERIFY:', 'PASS' if ok else 'FAIL')


if __name__ == '__main__':
    main()
