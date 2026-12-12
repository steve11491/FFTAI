#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
split_onnx_by_layers.py — 按 ultralytics 层级把 YOLO ONNX 拆成逐层子图 (FP32/QDQ-INT8 通吃)

输入: ultralytics 导出的 ONNX (节点名带 /model.N/ 前缀; QDQ 版自动处理权重反量化 plumbing)
输出: 每层一个独立 ONNX: model.NN_Type.onnx (单输入/单输出层边界重命名为 model.N_in/out)
      --verify: 克隆原模型把各层边界张量追加为图输出, ORT 跑一遍记录真值,
                逐层喂给子图对拍 (禁用图优化保证 QDQ/算子结构与原模型一致)

用法:
  python split_onnx_by_layers.py --onnx weights/best26n_seaships.onnx \
      --out weights/subgraphs/fp32 --pt weights/best26n_seaships.pt --verify
  python split_onnx_by_layers.py --onnx weights/best26n_seaships_int8.onnx \
      --out weights/subgraphs/int8 --pt weights/best26n_seaships.pt --verify

单层拆分 (交互式调试) 见同目录 extract_onnx_subgraph.py --module /model.N
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import onnx

sys.path.insert(0, str(Path(__file__).parent))
from extract_onnx_subgraph import extract  # noqa: E402


def layer_types_from_pt(pt_path):
    """从 ultralytics checkpoint 读 idx -> 模块类型短名"""
    import torch
    ckpt = torch.load(pt_path, map_location='cpu', weights_only=False)
    model = ckpt['model'] if isinstance(ckpt, dict) and 'model' in ckpt else ckpt
    return {int(m.i): type(m).__name__ for m in model.model}


def layer_indices(onnx_path):
    """从 ONNX 节点名收集出现的 model.N 层号"""
    m = onnx.load(onnx_path, load_external_data=False)
    idxs = set()
    for n in m.graph.node:
        if n.name.startswith('/model.'):
            idxs.add(int(n.name.split('/')[1].split('.')[1]))
    return sorted(idxs)


def split_all(onnx_path, out_dir, types=None, verify=False):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    idxs = layer_indices(onnx_path)
    print(f'{onnx_path}: 检测到 {len(idxs)} 层 -> {out_dir}')

    records = []
    for k in idxs:
        module = f'/model.{k}'
        tname = (types or {}).get(k, f'L{k}')
        fname = f'model.{k:02d}_{tname}.onnx'
        fpath = out_dir / fname
        try:
            model, included, bin_, bout, rename = extract(onnx_path, module, str(fpath))
        except Exception as e:
            print(f'  [FAIL] {module}: {e}')
            records.append({'layer': k, 'type': tname, 'file': fname, 'nodes': 0,
                            'in': [], 'out': [], 'verify': f'EXTRACT_FAIL: {e}'})
            continue
        nops = {}
        for n in included:
            nops[n.op_type] = nops.get(n.op_type, 0) + 1
        ops_str = ' '.join(f'{k2}x{v2}' for k2, v2 in sorted(nops.items(), key=lambda x: -x[1]))
        print(f'  {module:<10} {tname:<10} 节点{len(included):>4}  [{ops_str}]')
        records.append({'layer': k, 'type': tname, 'file': fname, 'nodes': len(included),
                        'in': list(bin_), 'out': list(bout), 'rename': rename,
                        'ops': nops, 'verify': 'skip'})

    if verify:
        verify_all(onnx_path, records, out_dir)

    with open(out_dir / '_summary.json', 'w', encoding='utf-8') as f:
        json.dump(records, f, ensure_ascii=False, indent=1)
    n_pass = sum(1 for r in records if r.get('verify') == 'PASS')
    n_bad = sum(1 for r in records if r.get('verify') not in ('PASS', 'skip'))
    print(f'\n完成: {len(records)} 个子图 -> {out_dir}  (清单 _summary.json)')
    if verify:
        print(f'验证: PASS {n_pass}, FAIL {n_bad}')


def verify_all(onnx_path, records, out_dir):
    """克隆原模型把边界张量追加为图输出 -> ORT 跑一遍记录真值 -> 逐层对拍"""
    import onnxruntime as ort
    from onnx import shape_inference

    base = onnx.load(onnx_path, load_external_data=False)
    inf = shape_inference.infer_shapes(base)
    vi = {v.name: v for v in inf.graph.value_info}
    gi = base.graph.input[0]
    dims = [d.dim_value or 1 for d in gi.type.tensor_type.shape.dim]
    rng = np.random.default_rng(0)
    img = rng.standard_normal(dims).astype(np.float32)

    existing = {o.name for o in base.graph.output}
    graph_ins = {i.name for i in base.graph.input}
    need = sorted({t for r in records for t in (r['in'] + r['out'])
                   if t and t not in graph_ins})  # 图输入真值=喂入的 img, 无需向 ORT 请求
    missing = [t for t in need if t not in existing and t not in vi]
    if missing:
        print(f'[verify] 警告: {len(missing)} 个张量无形状信息无法取值, 相关层将标记异常')
    need_ok = [t for t in need if t not in missing]

    probe = onnx.ModelProto()
    probe.CopyFrom(inf)
    for t in need_ok:
        if t not in existing:
            probe.graph.output.append(vi[t])

    so = ort.SessionOptions()
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
    sess = ort.InferenceSession(probe.SerializeToString(), so,
                                providers=['CPUExecutionProvider'])
    vals = sess.run(need_ok, {gi.name: img})
    rec = {gi.name: img}
    rec.update(dict(zip(need_ok, vals)))

    print('[verify] 逐层对拍 (禁用图优化, 边界张量取自完整模型一次前向)')
    for r in records:
        if r['nodes'] == 0:
            continue
        if any(t in missing for t in r['in'] + r['out']):
            r['verify'] = 'VERIFY_SKIP(no shape info)'
            continue
        try:
            sub_sess = ort.InferenceSession(str(Path(out_dir) / r['file']), so,
                                            providers=['CPUExecutionProvider'])
            feed_map = {r.get('rename', {}).get(t, t): rec[t] for t in r['in']}
            out_names = [r.get('rename', {}).get(t, t) for t in r['out']]
            got = sub_sess.run(out_names, feed_map)
            maxdiff = max(float(np.abs(a - b).max())
                          for a, b in zip(got, [rec[t] for t in r['out']]))
            r['verify'] = 'PASS' if maxdiff <= 1e-4 else 'DIFF!'
            r['maxdiff'] = maxdiff
            flag = '✓' if r['verify'] == 'PASS' else '✗'
            print(f"  {flag} model.{r['layer']:<2} {r['type']:<10} maxdiff={maxdiff:.2e}")
        except Exception as e:
            r['verify'] = f'VERIFY_ERR: {type(e).__name__}: {e}'
            print(f"  ✗ model.{r['layer']:<2} {r['type']:<10} {r['verify']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--onnx', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--pt', default=None, help='checkpoint, 用于文件命名 (模块类型)')
    ap.add_argument('--verify', action='store_true', help='onnxruntime 逐层数值对拍')
    args = ap.parse_args()

    types = layer_types_from_pt(args.pt) if args.pt else None
    split_all(args.onnx, args.out, types=types, verify=args.verify)


if __name__ == '__main__':
    main()
