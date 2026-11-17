#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""最小定址集: 8点, 仅 ch0 有效(mask=1000000000000000), 单一 scale/shift"""
import numpy as np, os
OUT = r'D:\project_PLF\FFTAI\rtl\rtl_tb\yolov5_tb\quan_tb\data_selfcheck_act_mc'
os.makedirs(OUT, exist_ok=True)
SC, SH = 28067, 7
ZPS = [-119, 77, 0, -1, 100, -128, 127, 42]
PTS = [(-15660,-27931), (10970,-11718), (100,200), (-1,-32769),
       (32767,-32768), (5,7), (-256,255), (12345,-12345)]
MASK = '1' + '0'*15

def rtl_round(prod, shift):
    k = 15 + shift
    q = prod >> k
    trunc = (prod >> (k-1)) & 1
    rest_bits = (prod >> 14) & ((1 << shift) - 1)
    rest = (rest_bits != 0) or ((prod & 0x3FFF) != 0)
    carry = bool(trunc) and not (prod < 0 and not rest)
    return q, carry

def sat(v): return -256 if v < -256 else (255 if v > 255 else v)

def acc_sat_half(h):
    bits = h & 0xFFFFF; sign = (bits >> 19) & 1; chk = (bits >> 15) & 0xF   # RTL 检查 bits[18:15](din[38:35]), 不含符号位
    if sign == 0 and chk != 0: return 32767
    if sign == 1 and chk != 0xF: return -32768
    v = bits & 0xFFFF
    return v - 0x10000 if v & 0x8000 else v

def silu(x): return x/(1.0+np.exp(-x))
def rha(x):
    f = np.floor(x)
    return int(f+1) if (x-f == 0.5 and x > 0) or (x-f > 0.5) else int(f)
S_IN, S_OUT = 0.28952, 0.038221
LUT = [sat(rha(silu((i-256)*S_IN)/S_OUT)) for i in range(512)]
open(os.path.join(OUT,'mc_lut.txt'),'w').write('\n'.join(map(str,LUT)))

def lane(acc16, zp, use_lut):
    q, c = rtl_round(acc16*SC, SH)
    q = q+1 if (c and q != 32767) else q
    s = sat(q)
    if use_lut: return LUT[s+256] & 0x3FF
    return ((0 if s < 0 else s) + zp) & 0x3FF

sr, er, ss, es = [], [], [], []
for (lo, hi), zp in zip(PTS, ZPS):
    zeros = ' '.join(['0 0']*15)
    sr.append(f"{MASK} {lo} {hi} {zeros} {SC} {SH} {zp}")
    ss.append(f"{MASK} {lo} {hi} {zeros} {SC} {SH}")
    l16, h16 = acc_sat_half(lo), acc_sat_half(hi)
    pr = (lane(h16,zp,0)<<10) | lane(l16,zp,0)
    ps = (lane(h16,0,1)<<10) | lane(l16,0,1)
    er.append(f"0 {pr}")
    es.append(f"0 {ps}")
    print(f"lo={lo:>7} hi={hi:>7} zp={zp:>5} | l16={l16:>7} h16={h16:>7} | relu期望={pr:7d} silu期望={ps:7d}")
open(os.path.join(OUT,'mc_stim_relu.txt'),'w').write('\n'.join(sr))
open(os.path.join(OUT,'mc_exp_relu.txt'),'w').write('\n'.join(er))
open(os.path.join(OUT,'mc_stim_silu.txt'),'w').write('\n'.join(ss))
open(os.path.join(OUT,'mc_exp_silu.txt'),'w').write('\n'.join(es))
print("写入 8+8 点 (仅ch0)")
