#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
gen_quan_act_mc_stim.py — multi_channel_quan_act_top 16通道自检数据生成
位级复刻链路: split_dat_sat(20b→16b, 含-32769→+32767怪癖) → rtl_round重量化
            → sat9 → 激活(relu+zp | LUT) → 10b通道打包
输出 data_selfcheck_act_mc/:
  mc_lut.txt       512 行 LUT
  mc_stim_relu.txt / mc_stim_silu.txt  每行: mask(16个0/1) 然后每通道 lo hi (ch0..ch15) scale shift [zp]
  mc_exp_relu.txt  / mc_exp_silu.txt   每行: ch packed  (仅 mask=1 的通道)
"""
import numpy as np
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'data_selfcheck_act_mc')
os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(20261113)
N_CH, N_PT = 16, 96
S_IN, S_OUT = 0.28952, 0.038221

def rtl_round(prod, shift):
    k = 15 + shift
    q = prod >> k
    trunc = (prod >> (k - 1)) & 1
    rest_bits = (prod >> 14) & ((1 << shift) - 1)
    rest = (rest_bits != 0) or ((prod & 0x3FFF) != 0)
    carry = bool(trunc) and not (prod < 0 and not rest)
    return q, carry

def sat(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)

def acc_sat_half(h20):
    """split_dat_sat int8 半通道精确语义"""
    bits = h20 & 0xFFFFF
    sign = (bits >> 19) & 1
    chk = (bits >> 15) & 0xF   # RTL 检查 bits[18:15](din[38:35]), 不含符号位
    if sign == 0 and chk != 0: return 32767
    if sign == 1 and chk != 0xF: return -32768
    v = bits & 0xFFFF
    return v - 0x10000 if v & 0x8000 else v

def silu(x):
    return x / (1.0 + np.exp(-x))

def round_half_away(x):
    f = np.floor(x)
    if x - f == 0.5:
        return int(f + 1) if x > 0 else int(f)
    return int(f + 1) if x - f > 0.5 else int(f)

LUT = [sat(round_half_away(silu((i - 256) * S_IN) / S_OUT), -256, 255) for i in range(512)]
with open(os.path.join(OUT, 'mc_lut.txt'), 'w') as f:
    f.write('\n'.join(map(str, LUT)))

def lane_result(acc16, scale, shift, mode, zp):
    q, c = rtl_round(acc16 * scale, shift)
    q = q + 1 if (c and q != 32767) else q
    s = sat(q, -256, 255)
    if mode == 'relu':
        a = (0 if s < 0 else s) + zp
        return a & 0x3FF
    return LUT[s + 256] & 0x3FF

def rand_20b():
    """随机 20b 半通道: 全域 + 边界带"""
    r = rng.random()
    if r < 0.7:
        return int(rng.integers(-32768, 32768))
    if r < 0.85:
        return int(rng.choice([-32769, -32770, -33000, 32767, -32768, 32768, 33000]))
    return int(rng.integers(-(2**19), 2**19))

PARAS = [(25408, 9), (28067, 7), (27374, 5), (17494, 7), (32767, 0), (-32768, 9)]

def gen_phase(mode, stim_name, exp_name):
    stim_lines, exp_lines = [], []
    for pi in range(N_PT):
        scale, shift = PARAS[pi % len(PARAS)]
        zp = int(rng.integers(-128, 128)) if mode == 'relu' else 0
        mask = ''.join('1' if rng.random() < 0.8 else '0' for _ in range(N_CH))
        row = [mask]
        for ch in range(N_CH):
            lo, hi = rand_20b(), rand_20b()
            row += [str(lo), str(hi)]
            if mask[ch] == '1':
                l16, h16 = acc_sat_half(lo), acc_sat_half(hi)
                packed = (lane_result(h16, scale, shift, mode, zp) << 10) | lane_result(l16, scale, shift, mode, zp)
                exp_lines.append(f"{ch} {packed}")
        row += [str(scale), str(shift)] + ([str(zp)] if mode == 'relu' else [])
        stim_lines.append(' '.join(row))
    open(os.path.join(OUT, stim_name), 'w').write('\n'.join(stim_lines))
    open(os.path.join(OUT, exp_name), 'w').write('\n'.join(exp_lines))
    return len(exp_lines)

n1 = gen_phase('relu', 'mc_stim_relu.txt', 'mc_exp_relu.txt')
n2 = gen_phase('silu', 'mc_stim_silu.txt', 'mc_exp_silu.txt')
print(f"relu: {N_PT}点/{n1}期望 | silu: {N_PT}点/{n2}期望 | LUT 512项")
