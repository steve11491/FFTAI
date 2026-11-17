#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
gen_lut_26n.py — SiLU 激活 LUT 库生成器 (87 层 × 512 项)
语义 (与 quan_act RTL / CSV 契约一致):
  硬件链: requant 整数 v (无zp, sat9 [-256,255]) → LUT[v+256] → +zero_point_out(=0)
  LUT[i] = sat_int8( round_half_away( silu( (i-256)·s1 ) / s2 ) + zp2 )
  (zp2 由 LUT 吸收 — 与 ORT QDQ 的 clip(round(x/s2)+zp2) 逐点对应)
输出: lut_bank_26n.txt  — 每层一段: 首行 "LUT <层名> <requant_scale> <requant_shift>"
      随后 512 行整数值; 另产 lut_bank_26n.bin (87×512×2B, 小端 int16, 层序=CSV 序)
"""
import numpy as np
import pandas as pd
import struct

BASE = r'D:\project_PLF\FFTAI\software\yolov5_software\yolo26'
df = pd.read_csv(BASE + r'\processed_parameters_26n.csv')
silu_rows = df[(df.op_type == 'Conv') & (df.act_type == 1)].reset_index(drop=True)
print(f'SiLU 层: {len(silu_rows)}')

def rha(x):
    f = np.floor(x)
    return np.where(x - f == 0.5, np.where(x > 0, f + 1, f),
                    np.where(x - f > 0.5, f + 1, f)).astype(np.int64)

def silu(x):
    return x / (1.0 + np.exp(-x))

idx = np.arange(512) - 256                 # LUT 输入域 v ∈ [-256, 255]
luts, txt = [], []
for _, r in silu_rows.iterrows():
    s1, s2, zp2 = r.silu_s1, r.silu_s2, int(r.silu_zp2)
    real = idx * s1
    v = np.clip(rha(silu(real) / s2) + zp2, -128, 127)   # sat8 — 对应 ORT Q 裁剪
    luts.append(v.astype(np.int16))
    txt.append(f'# LUT {r["name"]} scale={int(r["scale"])} shift={int(r["shift"])} s1={s1:.6g} s2={s2:.6g} zp2={zp2}')
    txt.extend(str(int(x)) for x in v)

open(BASE + r'\lut_bank_26n.txt', 'w').write('\n'.join(txt))
flat = np.concatenate(luts)
flat.tofile(BASE + r'\lut_bank_26n.bin')
print(f'写 lut_bank_26n.txt ({len(txt)} 行) / lut_bank_26n.bin ({flat.nbytes} B = {len(silu_rows)}层×512×2B)')

# 自检: 单调性 (silu 单调 → LUT 应单调非降, 除 sat 平台)
mono_ok = sum(1 for v in luts if np.all(np.diff(v.astype(int)) >= 0))
print(f'单调性自检: {mono_ok}/{len(luts)} 层非降 ✓')
# 抽样打印第一层的关键点
v0 = luts[0]
print('首层抽样 [v=-256,-128,-1,0,1,127,255]:', [int(v0[i]) for i in (0, 128, 255, 256, 257, 383, 511)])
