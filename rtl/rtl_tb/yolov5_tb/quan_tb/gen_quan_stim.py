#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
gen_quan_stim.py — quan_scale_shift_round 自检激励/期望生成器
参考模型严格按 RTL 实现 (round half away from zero; shift_true=15+shift;
饱和仅在 +1 路径对 +MAX; shift=0 时 rest 判断不含 bit14 — RTL 边角行为原样复刻)
输出: data_selfcheck/{stim_int8.txt, exp_int8.txt, stim_int16.txt, exp_int16.txt}
格式: stim 每行 = low high (int8双通道) 或 acc (int16); exp 每行 = 对应输出
每段使用一组 (scale, shift), 参数写在 para.txt (每行 scale shift)
"""
import numpy as np
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'data_selfcheck')
os.makedirs(OUT, exist_ok=True)

rng = np.random.default_rng(20261111)

# 覆盖: CSV 真实层参数 + 边角 shift
PARAS = [
    (25408, 9),   # model.0 (CSV 真实)
    (28067, 7),   # model.1
    (27374, 5),   # model.2/cv2
    (17494, 7),   # model.2/m.0/cv2
    (32767, 0),   # 尾数极值 + shift 边角 0
    (1, 15),      # 最小尾数 + shift 极值
    (-32768, 9),  # 负 scale 极值 (RTL 支持 signed scale)
]

def rtl_round(prod, shift):
    """按 quan_scale_shift_round.sv 的位级行为精确复刻"""
    k = 15 + shift
    q = prod >> k                                   # 算术右移 = floor
    trunc = (prod >> (k - 1)) & 1                   # .5 判位
    # rest = product bits [14+shift-1 : 14] (经 mask) | bits[13:0]; shift=0 时 mask=0 (RTL 原样)
    rest_bits = (prod >> 14) & ((1 << shift) - 1)
    rest = (rest_bits != 0) or ((prod & 0x3FFF) != 0)
    sign = prod < 0
    carry = bool(trunc) and not (sign and not rest)  # 负数恰好 .5 → 不进位
    return q, carry

def sat_add(q, carry, bits):
    """RTL 饱和: 仅 +1 路径在 ==MAX 时保持; 输出位宽 bits+1 (17/33)"""
    if carry:
        return q if q == (1 << (bits - 1)) - 1 else q + 1
    return q

# ---------- int8 双通道: 16b 累加器 × 每参数 64 点 ----------
N = 64
stim8, exp8 = [], []
for scale, shift in PARAS:
    for _ in range(N):
        lo = int(rng.integers(-32768, 32768))
        hi = int(rng.integers(-32768, 32768))
        stim8.append((lo, hi, scale, shift))
        for acc in (lo, hi):
            pass
        # 低/高通道分别算
        q1, c1 = rtl_round(lo * scale, shift)
        q2, c2 = rtl_round(hi * scale, shift)
        exp8.append((sat_add(q1, c1, 16), sat_add(q2, c2, 16)))

# 加入构造的恰好 .5 边角 (正/负 exact half)
for scale, shift in PARAS[:4]:
    k = 15 + shift
    base = 3 << (k - 1)                       # x = 3.5 → exact half
    for prod_signed in (base, -base):         # ±3.5
        acc = prod_signed // scale if prod_signed % scale == 0 else None
        if acc is not None and -32768 <= acc <= 32767:
            q, c = rtl_round(acc * scale, shift)
            stim8.append((acc, acc, scale, shift))
            exp8.append((sat_add(q, c, 16),) * 2)

with open(os.path.join(OUT, 'stim_int8.txt'), 'w') as f:
    for lo, hi, s, sh in stim8:
        f.write(f"{lo} {hi} {s} {sh}\n")
with open(os.path.join(OUT, 'exp_int8.txt'), 'w') as f:
    for a, b in exp8:
        f.write(f"{a} {b}\n")

# ---------- int16: 32b 累加器 ----------
stim16, exp16 = [], []
for scale, shift in PARAS:
    for _ in range(N):
        acc = int(rng.integers(-2**31, 2**31))
        stim16.append((acc, scale, shift))
        q, c = rtl_round(acc * scale, shift)
        exp16.append(sat_add(q, c, 32))
# 边角: 极值与 exact half
for scale, shift in PARAS[:4]:
    k = 15 + shift
    for acc in (2**31 - 1, -2**31, (3 << (k - 1)), -(3 << (k - 1))):
        stim16.append((acc, scale, shift))
        q, c = rtl_round(acc * scale, shift)
        exp16.append(sat_add(q, c, 32))

with open(os.path.join(OUT, 'stim_int16.txt'), 'w') as f:
    for acc, s, sh in stim16:
        f.write(f"{acc} {s} {sh}\n")
with open(os.path.join(OUT, 'exp_int16.txt'), 'w') as f:
    for v in exp16:
        f.write(f"{v}\n")

print(f"int8: {len(stim8)} 组 → stim_int8.txt / exp_int8.txt")
print(f"int16: {len(stim16)} 组 → stim_int16.txt / exp_int16.txt")
print(f"参数集 (scale,shift): {PARAS}")
