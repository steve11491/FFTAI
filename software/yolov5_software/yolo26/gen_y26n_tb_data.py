#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
gen_y26n_tb_data.py — 26n 首层 core TB 数据生成 (/model.1/conv/Conv, SiLU 全链)
真权重/真量化参数/真 LUT + 随机输入; golden = numpy RTL 语义全图
输出 yolo26/tb_data/model1/: input_tensor/kernel/bias/bias2_int8.txt + lut.txt + golden_omap_int8.txt
布局契约: psoc/utils.py 的 rearrange_total_*_nc1hwc0(c0=64, bus=64) — 与 case1 TB 读取循环配对
"""
import sys, os
import numpy as np
import pandas as pd
import onnx
from onnx import numpy_helper

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, r'D:\project_PLF\FFTAI\software\yolov5_software\psoc')
from utils import rearrange_total_imap_nc1hwc0, rearrange_total_kernel_nc1hwc0, rearrange_total_bias_nc1hwc0

LAYER = '/model.1/conv/Conv'
IH = IW = 20                     # 输入 20×20 (与 case1 同规模, 仿真快)
OUT = BASE + r'\tb_data\model1'
os.makedirs(OUT, exist_ok=True)

df = pd.read_csv(BASE + r'\processed_parameters_26n.csv')
row = df[df['name'] == LAYER].iloc[0]
ic, oc, kh, kw = int(row.in_channels), int(row.out_channels), 3, 3
OH = (IH + 2 - 3) // 2 + 1

m = onnx.load(BASE + r'\weights\best26n_seaships_int8.onnx')
inits = {i.name: numpy_helper.to_array(i) for i in m.graph.initializer}
producer = {o: n for n in m.graph.node for o in n.output}
conv = next(n for n in m.graph.node if n.name == LAYER)
w = inits[producer[conv.input[1]].input[0]].astype(np.int64)      # (32,16,3,3)
bq = inits[producer[conv.input[2]].input[0]].astype(np.int64)

def rha(x):
    f = np.floor(x)
    return np.where(x - f == 0.5, np.where(x > 0, f + 1, f),
                    np.where(x - f > 0.5, f + 1, f)).astype(np.int64)

# ---- 输入 & LUT ----
rng = np.random.default_rng(20261118)
q_in = rng.integers(-128, 128, size=(ic, IH, IW)).astype(np.int64)

s1, s2, zp1, zp2 = row.silu_s1, row.silu_s2, int(row.silu_zp1), int(row.silu_zp2)
idx = np.arange(512) - 256
LUT = np.clip(rha((idx * s1) / (1.0 + np.exp(-(idx * s1))) / s2) + zp2, -128, 127).astype(np.int64)

# ---- golden: RTL 语义全图 ----
zp_in = int(row.zero_point_in)
x = np.pad(q_in - zp_in, ((0,0),(1,1),(1,1)))
acc = np.zeros((oc, OH, OH), np.int64)
for i in range(kh):
    for j in range(kw):
        xs = x[:, i:i+2*OH:2, j:j+2*OH:2]
        acc += np.einsum('oi,ihw->ohw', w[:, :, i, j], xs)
acc += bq.reshape(oc, 1, 1)
scale, shift = int(row['scale']), int(row['shift'])
v = rha(acc * scale / (2 ** (15 + shift)))            # requant 整数 (无zp)
v = np.clip(v, -256, 255)                             # sat9 → LUT 索引域
final = LUT[v + 256]                                  # LUT 含 zp2, zp_out=0

# ---- 落盘 (c0=64 总线布局, 与 case1 TB 配对) ----
def save(fn, arr2d):
    np.savetxt(os.path.join(OUT, fn), arr2d, fmt='%d')

save('input_tensor_int8.txt', rearrange_total_imap_nc1hwc0(q_in, 64, is_int16=0, bus_width=64))
save('kernel_int8.txt',       rearrange_total_kernel_nc1hwc0(w, 64, is_int16=0, bus_width=64))
save('bias_int8.txt',         rearrange_total_bias_nc1hwc0(bq.reshape(oc,1,1), 64, is_int16=0, bus_width=64))
save('bias2_int8.txt',        rearrange_total_imap_nc1hwc0(np.zeros((oc,OH,OH),np.int64), 64, is_int16=0, bus_width=64))
save('lut.txt', LUT.reshape(512, 1))
save('golden_omap_int8.txt',  rearrange_total_imap_nc1hwc0(final, 64, is_int16=0, bus_width=64))

# 空的 int16 文件 (TB 会尝试读取, 给 0 行避免 fatal — fscanf 空文件返回0次即可)
for fn in ['input_tensor_int16.txt', 'kernel_int16.txt', 'bias_int16.txt', 'bias2_int16.txt']:
    open(os.path.join(OUT, fn), 'w').close()

print(f'层 {LAYER}: ic={ic} oc={oc} in {IH}x{IW} → out {OH}x{OH}')
print(f'scale={scale} shift={shift} zp_in={zp_in} zp_out=0 | silu s1={s1:.4g} s2={s2:.4g} zp2={zp2}')
print(f'golden 统计: min={final.min()} max={final.max()} 非零={int((final!=0).sum())}/{final.size}')
print('文件:', sorted(os.listdir(OUT)))
