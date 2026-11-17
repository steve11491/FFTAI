#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
gen_csv_26n.py — YOLO26n RTL 调度表生成器
从 QDQ int8 ONNX 提取逐层几何/量化参数 → processed_parameters_26n.csv

关键语义（承接 S3.1 已验证规则 + ②b 硬件设计）：
- requant = s_in·s_w/s_out_eff，frexp_int16 → (scale, shift)
- s_out_eff = 单一用途合并链(Add/Concat)终点 scale；多用途/终端 → 自身
- SiLU 层: act_type=1, requant 目标 = conv 输出自身 Q scale(s1)；
  LUT 内容由 (s1,zp1,s2,zp2) 离线生成（本表只记参数）
- C2PSA 整簇 → ps_offload 行（PL 停算，PS 计算，DDR 交接）
- 检测头 conv → is_output=1（结果落 DDR 供 PS 解码）
- 分块策略: basic_oc=32 / basic_ic=32 / basic_rs=k*k / basic_ow=oh=32（余数由 RTL 处理）
"""
import math
import onnx
import numpy as np
import pandas as pd
from onnx import numpy_helper

BASE = r'D:\project_PLF\FFTAI\software\yolov5_software\yolo26'
SRC = BASE + r'\weights\best26n_seaships_int8.onnx'
DST = BASE + r'\processed_parameters_26n.csv'

m = onnx.load(SRC)
inits = {i.name: numpy_helper.to_array(i) for i in m.graph.initializer}
producer, consumers = {}, {}
for n in m.graph.node:
    for o in n.output: producer[o] = n
    for i in n.input: consumers.setdefault(i, []).append(n)

def q_of(tensor):
    """张量的 (scale, zp): 产出它的 Q 节点(适用于 Q 的输出张量); 否则 None"""
    n = producer.get(tensor)
    if n is not None and n.op_type == 'QuantizeLinear' and len(n.input) > 2:
        return float(inits[n.input[1]]), int(inits[n.input[2]])
    if n is not None and n.op_type == 'QuantizeLinear':
        return float(inits[n.input[1]]), 0
    return None, None

def consumer_q(tensor):
    """FP 张量被哪个 Q 消费 → (scale, zp); 无则 (None, None)"""
    for c in consumers.get(tensor, []):
        if c.op_type == 'QuantizeLinear' and c.input[1] in inits:
            zp = int(inits[c.input[2]]) if len(c.input) > 2 and c.input[2] in inits else 0
            return float(inits[c.input[1]]), zp
    return None, None

def qdq_chain_out(t):
    """t (FP 张量) 被哪个 Q 消费 → 其 DQ 的输出张量名"""
    for c in consumers.get(t, []):
        if c.op_type == 'QuantizeLinear':
            for d in consumers.get(c.output[0], []):
                if d.op_type == 'DequantizeLinear':
                    return d.output[0]
    return None

def frexp_int16(x):
    x = max(-1.0, min(x, 1.0 - 1e-15))
    shift = math.ceil(abs(math.log2(abs(x)))) - 1 if x != 0 else 0
    if shift > 15: mant = round(x / 2**-30); shift = 15
    else: mant = round(x / 2**(-15 - shift))
    if mant >= 2**15 - 1: mant = 2**15 - 1
    elif mant <= -2**15: mant = -2**15
    return int(mant), int(shift)

def eff_out_scale(conv, s_self):
    """S3.1 单一用途合并链折叠 (Add/Concat); 多用途或计算读取 → 停"""
    nxt = qdq_chain_out(conv.output[0])
    if nxt is None: return s_self
    scale = s_self; cur = nxt
    for _ in range(6):
        cs = consumers.get(cur, [])
        merges = [c for c in cs if c.op_type in ('Add', 'Concat')]
        if len(cs) != 1 or not merges: break
        s2, cur2 = None, None
        for q in consumers.get(merges[0].output[0], []):
            if q.op_type == 'QuantizeLinear':
                s2 = float(inits[q.input[1]])
                for d in consumers.get(q.output[0], []):
                    if d.op_type == 'DequantizeLinear': cur2 = d.output[0]
        if s2 is None or cur2 is None: break
        scale, cur = s2, cur2
    return scale

# ---- 图输入 scale ----
img_scale, img_zp = 1.0/255.0, -128
for n in m.graph.node:
    if n.op_type == 'QuantizeLinear' and n.input[0] == 'images':
        img_scale = float(inits[n.input[1]])
        img_zp = int(inits[n.input[2]]) if len(n.input) > 2 else 0
        break

# ---- 逐节点扫描 (ONNX 序即拓扑序) ----
rows = []
tensor_scale = {}          # DQ 输出张量 → (scale, zp) — 下游 conv 的 s_in
weight_addr = bias_addr = 0

# 预登记: 所有 DQ 输出张量 → (scale, zp)
for _n in m.graph.node:
    if _n.op_type == 'DequantizeLinear':
        _q = producer.get(_n.input[0])
        if _q is not None and _q.op_type == 'QuantizeLinear' and _q.input[1] in inits:
            _s = float(inits[_q.input[1]])
            _zp = int(inits[_q.input[2]]) if len(_q.input) > 2 and _q.input[2] in inits else 0
            tensor_scale[_n.output[0]] = (_s, _zp)
ps_blocks_seen = set()

def geom_of(node):
    at = {a.name: a for a in node.attribute}
    g = lambda k, d=None: list(at[k].ints) if k in at else d
    return g('kernel_shape'), g('strides', [1,1]), g('pads', [0,0,0,0]), g('dilations', [1,1]), at.get('group', None)

for node in m.graph.node:
    op = node.op_type
    nm = node.name or node.output[0]

    # ---- SiLU (Sigmoid+Mul): 不出CSV行, 记录下游域 ----
    if op == 'Mul':
        # 判定 silu: 输入之一来自 Sigmoid
        sig = producer.get(node.input[0]) if producer.get(node.input[0]) and producer[node.input[0]].op_type == 'Sigmoid' else \
              producer.get(node.input[1]) if producer.get(node.input[1]) and producer[node.input[1]].op_type == 'Sigmoid' else None
        if sig is not None:
            src = sig.input[0]  # DQ 输出
            out_s, out_z = q_of(node.output[0])  # Mul 输出的 Q (若被量化)
            if out_s is not None:
                tensor_scale[node.output[0]] = (out_s, out_z)
            continue

    if op == 'Conv':
        k, st, pads, dil, group = geom_of(node)
        wname = producer[node.input[1]].input[0]
        w = inits[wname]
        oc, ic, kh, kw = w.shape
        s_w = float(inits[producer[node.input[1]].input[1]])
        # 输入 scale: 图输入 或 上游 DQ 记录
        if node.input[0] == 'images' or producer.get(node.input[0]) is None and node.input[0] not in tensor_scale:
            s_in, zp_in = img_scale, img_zp
        else:
            s_in, zp_in = tensor_scale.get(node.input[0], (img_scale, img_zp))
        # 自身输出 Q (conv 输出是 FP 张量, Q 是其消费者)
        s_self, zp_self = consumer_q(node.output[0])
        if s_self is None:
            s_self, zp_self = 1.0, 0   # 浮点区 conv (ps_offload 簇内等)
        # SiLU 判定: 输出的 DQ 消费者是 Sigmoid → act_type=1, requant 目标=自身
        nxt = qdq_chain_out(node.output[0])
        is_silu = False; s1 = zp1 = s2 = zp2 = None
        if nxt is not None:
            for c in consumers.get(nxt, []):
                if c.op_type == 'Sigmoid':
                    is_silu = True; break
        if is_silu:
            s1, zp1 = s_self, zp_self
            # silu 输出域: Mul(conv_dq, DQ(Q(Sigmoid(conv_dq)))) — Mul 直连消费 conv-DQ
            for c in consumers.get(nxt, []):
                if c.op_type == 'Mul':
                    s2, zp2 = consumer_q(c.output[0])
            s_out_eff = s1
        else:
            s_out_eff = eff_out_scale(node, s_self)
            # 下游域记录: 沿合并链后供后续 s_in 查询由 tensor_scale 在 Q/DQ 处统一登记
        requant = s_in * s_w / s_out_eff
        mant, shift = frexp_int16(requant)
        # 权重/偏置布局 (v5 bins 格式: ic补4, oc补32)
        ic_pad = math.ceil(ic/4)*4
        oc_pad = math.ceil(oc/32)*32
        wbytes = oc_pad * ic_pad * kh * kw
        bbytes = oc_pad * 2
        ph, pw = pads[2], pads[0]   # ONNX pads=[x1_begin,x2_begin,x1_end,x2_end] → top,left,top_end,left_end
        rows.append({
            'name': nm, 'op_type': 'Conv', 'is_output': 0, 'is_resize': 0,
            'is_fft': 0, 'is_int16': 0, 'relu_enable': 0,
            'act_type': 1 if is_silu else 0,
            'silu_s1': s1, 'silu_zp1': zp1, 'silu_s2': s2, 'silu_zp2': zp2,
            'use_quan_external': 1, 'use_bias_external': 1, 'bias_mode_external': 0,
            'use_bias2_add_external': 0,
            'is_pool': 0, 'pool_type': 0, 'conv_type': 0 if (group or 1) == 1 else 2,
            'left_padding': pads[0], 'top_padding': pads[1],
            'right_padding': pads[2], 'bottom_padding': pads[3],
            'kernel_height': kh, 'kernel_width': kw,
            'stride_x': st[1], 'stride_y': st[0],
            'dilation_x': dil[1], 'dilation_y': dil[0],
            'zero_point_in': zp_in, 'zero_point_out': 0 if is_silu else zp_self,  # SiLU: zp2 由 LUT 吸收, 硬件 zp 级置 0
            'scale_fp32': requant, 'scale': mant, 'shift': shift,
            'in_channels': ic, 'out_channels': oc,
            'basic_oc': 32, 'basic_ic': 32, 'basic_rs': kh*kw,
            'basic_ow': 32, 'basic_oh': 32,
            'weight_addr': weight_addr, 'bias_addr': bias_addr,
            'weight_bytes': wbytes, 'bias_bytes': bbytes,
            'input_scale': s_in, 'weight_scale': s_w, 'out_scale_eff': s_out_eff,
        })
        weight_addr += wbytes; bias_addr += bbytes
        # 终端检测: 输出供 Reshape/Slice/Sub (检测头) → is_output=1
        nxt2 = qdq_chain_out(node.output[0])
        if nxt2 is not None:
            for c in consumers.get(nxt2, []):
                if c.op_type in ('Reshape', 'Sub', 'Slice', 'Transpose', 'Concat') and 'Concat' != c.op_type:
                    rows[-1]['is_output'] = 1; break
            # 头 conv: 消费者是 Split(26头)
            for c in consumers.get(nxt2, []):
                if c.op_type == 'Split':
                    rows[-1]['is_output'] = 1; break
        continue

    if op in ('Sigmoid', 'Add', 'Concat', 'Transpose', 'Reshape', 'Sub', 'Div', 'Slice', 'Split'):
        s, z = q_of(node.output[0])
        if s is not None:
            tensor_scale[node.output[0]] = (s, z)
        elif node.input[0] in tensor_scale:
            tensor_scale[node.output[0]] = tensor_scale[node.input[0]]
        continue

    if op == 'MaxPool':
        k, st, pads, dil, _ = geom_of(node)
        kh, kw = k
        rows.append({
            'name': nm, 'op_type': 'MaxPool', 'is_output': 0, 'is_resize': 0,
            'is_fft': 0, 'is_int16': 0, 'relu_enable': 0, 'act_type': 0,
            'silu_s1': None, 'silu_zp1': None, 'silu_s2': None, 'silu_zp2': None,
            'use_quan_external': 0, 'use_bias_external': 0, 'bias_mode_external': 0,
            'use_bias2_add_external': 0, 'is_pool': 1, 'pool_type': 0, 'conv_type': 0,
            'left_padding': pads[0], 'top_padding': pads[1],
            'right_padding': pads[2], 'bottom_padding': pads[3],
            'kernel_height': kh, 'kernel_width': kw,
            'stride_x': st[1], 'stride_y': st[0],
            'dilation_x': 1, 'dilation_y': 1,
            'zero_point_in': 0, 'zero_point_out': 0,
            'scale_fp32': 0, 'scale': 0, 'shift': 0,
            'in_channels': 0, 'out_channels': 0,
            'basic_oc': 0, 'basic_ic': 0, 'basic_rs': kh*kw,
            'basic_ow': 32, 'basic_oh': 32,
            'weight_addr': 0, 'bias_addr': 0, 'weight_bytes': 0, 'bias_bytes': 0,
            'input_scale': None, 'weight_scale': None, 'out_scale_eff': None,
        })
        s, z = q_of(node.output[0])
        if s is None and node.input[0] in tensor_scale:
            tensor_scale[node.output[0]] = tensor_scale[node.input[0]]
        elif s is not None:
            tensor_scale[node.output[0]] = (s, z)
        continue

    if op == 'Resize':
        rows.append({**{k: rows[-1][k] for k in rows[-1] if k not in ()},
                     **{'name': nm, 'op_type': 'Resize', 'is_resize': 1, 'is_pool': 0,
                        'kernel_height': 1, 'kernel_width': 1, 'act_type': 0,
                        'left_padding': 0, 'top_padding': 0, 'right_padding': 0, 'bottom_padding': 0,
                        'stride_x': 2, 'stride_y': 2,
                        'weight_addr': 0, 'bias_addr': 0, 'weight_bytes': 0, 'bias_bytes': 0,
                        'scale_fp32': 0, 'scale': 0, 'shift': 0}}) if rows else None
        s, z = q_of(node.output[0])
        if s is None and node.input[0] in tensor_scale:
            tensor_scale[node.output[0]] = tensor_scale[node.input[0]]
        elif s is not None:
            tensor_scale[node.output[0]] = (s, z)
        continue

    if op in ('MatMul', 'Softmax'):
        # attention 簇 → ps_offload 行 (按模块前缀去重: model.10 / model.22 各一行)
        blk = nm.split('/attn/')[0] if '/attn/' in nm else nm.split('/ffn/')[0]
        if blk not in ps_blocks_seen:
            ps_blocks_seen.add(blk)
            rows.append({'name': blk.replace('/model.', 'model.') + '_ps_offload',
                         'op_type': 'ps_offload',
                         'is_output': 0, 'is_resize': 0, 'is_fft': 0, 'is_int16': 0,
                         'relu_enable': 0, 'act_type': 0,
                         'silu_s1': None, 'silu_zp1': None, 'silu_s2': None, 'silu_zp2': None,
                         'note': 'attention block computed on PS'})
        s, z = q_of(node.output[0])
        if s is not None: tensor_scale[node.output[0]] = (s, z)
        continue

df = pd.DataFrame(rows)
df.to_csv(DST, index=False)
print(f'生成 {DST}: {len(df)} 行')
print(df['op_type'].value_counts().to_string())
conv = df[df.op_type == 'Conv']
print(f'Conv: {len(conv)} | SiLU(act_type=1): {int(conv.act_type.sum())} | is_output: {int(conv.is_output.sum())}')
print(f'requant 范围: {conv.scale_fp32.min():.3e} ~ {conv.scale_fp32.max():.3e} | 全部(0,1): {bool(((conv.scale_fp32>0)&(conv.scale_fp32<1)).all())}')
print(f'权重总字节: {int(conv.weight_bytes.sum())} ({int(conv.weight_bytes.sum())/1e6:.2f}MB) | 偏置: {int(conv.bias_bytes.sum())}')
bad = conv[(conv.scale_fp32 <= 0) | (conv.scale_fp32 >= 1)]
if len(bad): print('requant 越界层:\n', bad[['name','scale_fp32']].to_string())