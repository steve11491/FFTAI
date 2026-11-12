#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
gen_quan_act_stim.py — quan_act 自检激励/期望生成（relu 回归 + SiLU-LUT 两阶段）
参考模型位级复刻 RTL: rtl_round(重量化, round-half-away) → sat9 → 激活(relu|LUT) → +zp → 打包
输出 data_selfcheck_act/:
  lut.txt        512 行: LUT[i] = sat9(round_half_away(silu((i-256)*s_in)/s_out))
  stim_relu.txt  每行: lo hi scale shift zp (int8 双通道, act_type=0)
  exp_relu.txt   每行: 打包输出(20bit 无符号, {hi[9:0],lo[9:0]})
  stim_silu.txt  每行: lo hi scale shift (zp 恒 0, act_type=1)
  exp_silu.txt   同上格式
"""
import numpy as np
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'data_selfcheck_act')
os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(20261112)

S_IN, S_OUT = 0.28952, 0.038221   # 真实层 scale 对 (model.0 输出 → 4/C3 Add 域)

def rtl_round(prod, shift):
    k = 15 + shift
    q = prod >> k
    trunc = (prod >> (k - 1)) & 1
    rest_bits = (prod >> 14) & ((1 << shift) - 1)
    rest = (rest_bits != 0) or ((prod & 0x3FFF) != 0)
    carry = bool(trunc) and not (prod < 0 and not rest)
    return q, carry

def sat(v, lo=-256, hi=255):
    return lo if v < lo else (hi if v > hi else v)

def silu(x):
    return x / (1.0 + np.exp(-x))

def round_half_away(x):
    f = np.floor(x)
    if x - f == 0.5:
        return int(f + 1) if x > 0 else int(f)
    return int(f + 1) if x - f > 0.5 else int(f)

# ---- LUT: 512 项 ----
LUT = []
for i in range(512):
    v = i - 256
    LUT.append(sat(round_half_away(silu(v * S_IN) / S_OUT)))
with open(os.path.join(OUT, 'lut.txt'), 'w') as f:
    f.write('\n'.join(str(v) for v in LUT))

def exp_lane_relu(acc_lo, acc_hi, scale, shift, zp):
    out = []
    for acc in (acc_lo, acc_hi):
        q, c = rtl_round(acc * scale, shift)
        q = q + 1 if (c and q != 32767) else q
        s = sat(q)
        s = 0 if s < 0 else s            # relu_enable=1
        out.append((s + zp) & 0x3FF)     # 10-bit 通道
    return (out[1] << 10) | out[0]       # {hi, lo} 打包

def exp_lane_lut(acc_lo, acc_hi, scale, shift):
    out = []
    for acc in (acc_lo, acc_hi):
        q, c = rtl_round(acc * scale, shift)
        q = q + 1 if (c and q != 32767) else q
        s = sat(q)
        out.append(LUT[s + 256] & 0x3FF)
    return (out[1] << 10) | out[0]

# ---- 阶段A: relu 回归 (64 点, 含 zp) ----
PARAS = [(25408, 9), (28067, 7), (27374, 5), (32767, 0), (1, 15), (-32768, 9)]
rows_s, rows_e = [], []
for scale, shift in PARAS:
    for _ in range(24):
        lo = int(rng.integers(-32768, 32768)); hi = int(rng.integers(-32768, 32768))
        zp = int(rng.integers(-128, 128))
        rows_s.append(f"{lo} {hi} {scale} {shift} {zp}")
        rows_e.append(str(exp_lane_relu(lo, hi, scale, shift, zp)))
open(os.path.join(OUT, 'stim_relu.txt'), 'w').write('\n'.join(rows_s))
open(os.path.join(OUT, 'exp_relu.txt'), 'w').write('\n'.join(rows_e))

# ---- 阶段B: silu LUT (64 点) ----
rows_s, rows_e = [], []
for scale, shift in PARAS[:4]:
    for _ in range(32):
        lo = int(rng.integers(-32768, 32768)); hi = int(rng.integers(-32768, 32768))
        rows_s.append(f"{lo} {hi} {scale} {shift}")
        rows_e.append(str(exp_lane_lut(lo, hi, scale, shift)))
open(os.path.join(OUT, 'stim_silu.txt'), 'w').write('\n'.join(rows_s))
open(os.path.join(OUT, 'exp_silu.txt'), 'w').write('\n'.join(rows_e))

print(f"LUT 512 项 (s_in={S_IN}, s_out={S_OUT})")
print(f"relu 回归: {len(rows_e)} 组 | silu LUT: {len(rows_e)} 组")
print(f"LUT 抽样 [0/128/256/384/511] = {[LUT[i] for i in (0,128,256,384,511)]}")
