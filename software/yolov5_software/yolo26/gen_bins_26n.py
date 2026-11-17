#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
gen_bins_26n.py — 26n 权重/偏置 bins 生成 (布局复用 v5 逆向成果)
布局: 逐层 [oc_tile][kh][kw][ic_pad4][32oc] C 序展平 (v5 gen_weight_bias_bin 59/60 验证的同款;
      26n 无 6×6 stem → v5 那个未解的 model.0 特例自动不存在)
bias: int32 → int16 直接赋值 (v5 实证值域在 int16 内; 本脚本再校验)
输出: bins_26n/weight_int8.bin + bias_int16.bin; 尺寸必须与 CSV 求和逐字节相等
"""
import os
import struct
import numpy as np
import pandas as pd
import onnx
from onnx import numpy_helper

BASE = r'D:\project_PLF\FFTAI\software\yolov5_software\yolo26'
SRC = BASE + r'\weights\best26n_seaships_int8.onnx'
df = pd.read_csv(BASE + r'\processed_parameters_26n.csv')
OUT = BASE + r'\bins_26n'
os.makedirs(OUT, exist_ok=True)

m = onnx.load(SRC)
inits = {i.name: numpy_helper.to_array(i) for i in m.graph.initializer}
producer = {}
for n in m.graph.node:
    for o in n.output: producer[o] = n

def layer_data(name):
    conv = next(n for n in m.graph.node if n.name == name and n.op_type == 'Conv')
    w = inits[producer[conv.input[1]].input[0]].astype(np.int64)
    b = inits[producer[conv.input[2]].input[0]].astype(np.int64) if len(conv.input) > 2 else None
    return w, b

wchunks, bchunks = [], []
n_ok = 0
bias_oob = []
for _, r in df[df.op_type == 'Conv'].iterrows():
    w, b = layer_data(r['name'])
    oc, ic, kh, kw = w.shape
    ic_pad = -(-ic // 4) * 4
    oc_pad = -(-oc // 32) * 32
    if ic % 4:
        w = np.concatenate([w, np.zeros((oc, ic_pad - ic, kh, kw), np.int64)], axis=1)
    if oc_pad > oc:
        w = np.concatenate([w, np.zeros((oc_pad - oc, ic_pad, kh, kw), np.int64)], axis=0)
    tiles = oc_pad // 32
    packed = w.reshape(tiles, 32, ic_pad, kh, kw).transpose(0, 3, 4, 2, 1).flatten()
    assert packed.size == r.weight_bytes, (r['name'], packed.size, r.weight_bytes)
    wchunks.append(packed.astype(np.int8))
    # bias
    if b is None:
        b = np.zeros(oc, np.int64)
    if np.abs(b).max() > 32767:
        bias_oob.append((r['name'], int(np.abs(b).max())))
    bpad = np.zeros(oc_pad, np.int64); bpad[:oc] = b
    assert bpad.astype(np.int16).nbytes == r.bias_bytes
    bchunks.append(bpad.astype(np.int16))
    n_ok += 1

wb = np.concatenate(wchunks); bb = np.concatenate(bchunks)
wb.tofile(os.path.join(OUT, 'weight_int8.bin'))
bb.tofile(os.path.join(OUT, 'bias_int16.bin'))
csv_w = int(df[df.op_type == 'Conv'].weight_bytes.sum())
csv_b = int(df[df.op_type == 'Conv'].bias_bytes.sum())
print(f'层: {n_ok} | weight bin {wb.nbytes}B vs CSV {csv_w}B 匹配={wb.nbytes == csv_w}'
      f' | bias bin {bb.nbytes}B vs CSV {csv_b}B 匹配={bb.nbytes == csv_b}')
print(f'bias int16 越界层: {bias_oob if bias_oob else "无"}')
