#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
spot_check_26n.py — CSV 调度表数值点验
方法: INT8 图扩展目标中间张量为输出 → ORT 执行（QDQ 语义）→ 取整数域
      vs numpy 按 CSV+RTL 语义仿真（round-half-away requant + SiLU LUT）
抽验: /model.2/cv1/conv (SiLU 层, 输入链跨 silu s2) 等 3 层
判定: 整数 q 逐点比较; 允许 .5 tie 边界 ±1LSB (ORT round-even vs RTL half-away)
"""
import onnx, onnxruntime as ort
import numpy as np
import pandas as pd
from onnx import numpy_helper

BASE = r'D:\project_PLF\FFTAI\software\yolov5_software\yolo26'
LAYERS = ['/model.2/cv1/conv/Conv', '/model.5/conv/Conv', '/model.0/conv/Conv']

m = onnx.load(BASE + r'\weights\best26n_seaships_int8.onnx')
df = pd.read_csv(BASE + r'\processed_parameters_26n.csv')
m = onnx.shape_inference.infer_shapes(m)
inits = {i.name: numpy_helper.to_array(i) for i in m.graph.initializer}
producer, consumers = {}, {}
for n in m.graph.node:
    for o in n.output: producer[o] = n
    for i in n.input: consumers.setdefault(i, []).append(n)

def qdq_out_fp(t):  # FP 张量 → 其 Q→DQ 链输出的 FP 名
    for c in consumers.get(t, []):
        if c.op_type == 'QuantizeLinear':
            for d in consumers.get(c.output[0], []):
                if d.op_type == 'DequantizeLinear':
                    return d.output[0]

def rha(x):  # round half away from zero (RTL 约定)
    f = np.floor(x)
    return np.where(x - f == 0.5, np.where(x > 0, f + 1, f), np.where(x - f > 0.5, f + 1, f)).astype(np.int64)

def sat(v, lo, hi):
    return np.clip(v, lo, hi)

rng = np.random.default_rng(42)

for lname in LAYERS:
    row = df[df.name == lname].iloc[0]
    conv = next(n for n in m.graph.node if n.name == lname)
    wq = producer[conv.input[1]]
    w_int8 = inits[wq.input[0]].astype(np.int64)          # (oc, ic, kh, kw)
    bias_q = inits[producer[conv.input[2]].input[0]].astype(np.int64)
    oc, ic, kh, kw = w_int8.shape

    # 输入张量: 随机图输入一路跑到该层之前? 太重 — 直接给该层输入张量喂随机值:
    # 取输入 DQ 输出名 in_fp, 构造量化域随机 q_in, 反量化成 FP 喂给扩展图
    in_fp = conv.input[0]
    in_qname = producer[in_fp].input[0]
    s_in, zp_in = row.input_scale, int(row.zero_point_in)
    _vi = {v.name: [d.dim_value for d in v.type.tensor_type.shape.dim] for v in m.graph.value_info}
    _sh = _vi.get(in_fp, [1, ic, 160, 160]); H, W = _sh[2] or 160, _sh[3] or 160
    q_in = rng.integers(-128, 128, size=(1, ic, H, W)).astype(np.float32)
    x_fp = (q_in - zp_in) * s_in

    # 输出抓取: conv 输出 DQ (s1 域) 与 silu Mul 输出 DQ (s2 域)
    out1_fp = qdq_out_fp(conv.output[0])
    mul = next(c for c in consumers.get(qdq_out_fp(conv.output[0]), []) if c.op_type == 'Mul')
    out2_fp = qdq_out_fp(mul.output[0])

    _tmp = __import__('tempfile').gettempdir().replace(chr(92), '/') + '/_cut26n.onnx'
    m2 = onnx.utils.extract_model(BASE + '/weights/best26n_seaships_int8.onnx', _tmp, [in_fp], [out1_fp, out2_fp])
    sess = ort.InferenceSession(onnx.load(_tmp).SerializeToString())
    res = sess.run(None, {in_fp: x_fp.astype(np.float32)})
    names = [o.name for o in sess.get_outputs()]
    got1 = res[names.index(out1_fp)]   # s1 域 DQ 输出
    got2 = res[names.index(out2_fp)]   # s2 域 DQ 输出

    # ---- numpy RTL 语义仿真 ----
    pad = int(row.top_padding)
    x = np.pad(q_in.astype(np.int64) - zp_in, ((0,0),(0,0),(pad,pad),(int(row.left_padding),int(row.right_padding))))
    st_y, st_x = int(row.stride_y), int(row.stride_x)
    oh = (x.shape[2]-kh)//st_y + 1; ow = (x.shape[3]-kw)//st_x + 1
    acc = np.zeros((1, oc, oh, ow), np.int64)
    w = w_int8
    for i in range(kh):
        for j in range(kw):
            xs = x[:, :, i:i+st_y*oh:st_y, j:j+st_x*ow:st_x]      # (1,ic,oh,ow)
            acc += np.einsum('oi,ihw->ohw', w[:, :, i, j], xs[0])
    acc = acc[None] + bias_q.reshape(1, oc, 1, 1)

    scale, shift = int(row['scale']), int(row['shift'])
    v1 = rha(acc * scale / (2 ** (15 + shift))) + int(row.silu_zp1)
    v1 = sat(v1, -128, 127)

    # SiLU LUT 语义
    s1, s2, zp2 = row.silu_s1, row.silu_s2, int(row.silu_zp2)
    real = (v1 - int(row.silu_zp1)) * s1
    silu_v = real / (1.0 + np.exp(-real))
    v2 = sat(rha(silu_v / s2) + zp2, -128, 127)

    # ---- ORT 整数域反推 ----
    q_ort1 = np.clip(np.round(got1 / row.silu_s1).astype(np.int64) + int(row.silu_zp1), -128, 127)
    q_ort2 = np.clip(np.round(got2 / s2).astype(np.int64) + zp2, -128, 127)

    d1 = np.abs(v1 - q_ort1); d2 = np.abs(v2 - q_ort2)
    print(f'{lname}: s1域 全等={np.mean(d1==1.0*0)*100:.2f}% max|Δ|={d1.max()} | '
          f's2域(silu后) 全等={np.mean(d2==0)*100:.2f}% max|Δ|={d2.max()}')