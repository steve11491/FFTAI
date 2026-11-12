#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
gen_weight_bias_bin.py — 重建的权重/偏置二进制导出器（YOLOv5 AI 引擎 RTL 布局）

从量化 ONNX (QDQ, int8) 提取逐层 weight_quantized(int8)/bias_quantized(int32)，
按 processed_parameters.csv 的层调度序与地址清单打包为：
  weight_nc1hwc0_all_int8.bin  — 逐层 [oc/4, ic_pad4, taps, c0=4] C序展平
  bias_nc1hwc0_all_int16.bin   — 逐层 int32 → int16 映射（映射规则由对拍确定）

验收：输出与 psoc/bin_file/weight_bias/ 库内 bin 逐字节一致（sha256 全等）。
"""
import os
import sys
import numpy as np
import pandas as pd
import onnx
from onnx import numpy_helper

HERE = os.path.dirname(os.path.abspath(__file__))
QUANT_MODEL = os.path.join(HERE, 'quant_chain', 'model_quant_int.onnx')
CSV_PATH = os.path.join(HERE, 'processed_parameters.csv')
REF_DIR = os.path.join(HERE, '..', 'psoc', 'bin_file', 'weight_bias')
OUT_DIR = os.path.join(HERE, 'rerun_bins')


def load_quant_model(path):
    """沿计算图解析: 返回 {conv节点名: {'weight': int8数组, 'bias': int32数组}}"""
    m = onnx.load(path)
    inits = {i.name: numpy_helper.to_array(i) for i in m.graph.initializer}
    # 产出者索引: 张量名 -> 产生它的节点
    producer = {}
    for n in m.graph.node:
        for out in n.output:
            producer[out] = n
    layers = {}
    for n in m.graph.node:
        if n.op_type != 'Conv':
            continue
        info = {}
        # input[1] = 权重 (DequantizeLinear 输出)
        wsrc = producer.get(n.input[1])
        if wsrc is not None and wsrc.op_type == 'DequantizeLinear':
            wname = wsrc.input[0]
            if wname in inits:
                info['weight'] = inits[wname]
        # input[2] = 偏置 (DequantizeLinear 输出, int32)
        if len(n.input) > 2:
            bsrc = producer.get(n.input[2])
            if bsrc is not None and bsrc.op_type == 'DequantizeLinear':
                bname = bsrc.input[0]
                if bname in inits:
                    info['bias'] = inits[bname]
        layers[n.name] = info
    return layers


def pack_weight_int8(w_int8, oc_pad=0):
    """(oc, ic, kh, kw) -> bin 段 (C序展平)
    实证布局(逐层对拍反推):
      1. ic 补零到 4 的倍数 (model.0: 3->4); oc 补零到 oc_pad (CSV basic_oc, 检测头 33->64)
      2. oc 按 32 分块(PE 组), 块在最外层
      3. 块内 [kh, kw, ic, oc_tile] — 1x1 层 kh=kw=1 退化为 [ic, oc32]
    """
    oc, ic, kh, kw = w_int8.shape
    if ic % 4 != 0:
        pad = np.zeros((oc, 4 - ic % 4, kh, kw), dtype=w_int8.dtype)
        w_int8 = np.concatenate([w_int8, pad], axis=1)
        ic = w_int8.shape[1]
    if oc_pad > oc:
        pad = np.zeros((oc_pad - oc, ic, kh, kw), dtype=w_int8.dtype)
        w_int8 = np.concatenate([w_int8, pad], axis=0)
        oc = oc_pad
    tiles = oc // 32
    x = w_int8.reshape(tiles, 32, ic, kh, kw)      # [tile, oc32, ic, kh, kw]
    return x.transpose(0, 3, 4, 2, 1).flatten()    # [tile, kh, kw, ic, oc32]


def main():
    inits = load_quant_model(QUANT_MODEL)
    df = pd.read_csv(CSV_PATH)
    os.makedirs(OUT_DIR, exist_ok=True)

    ref_w = np.fromfile(os.path.join(REF_DIR, 'weight_nc1hwc0_all_int8.bin'), dtype=np.int8)
    ref_b = np.fromfile(os.path.join(REF_DIR, 'bias_nc1hwc0_all_int16.bin'), dtype=np.int16)
    wbin = np.zeros(len(ref_w), dtype=np.int8)
    bbin = np.zeros(len(ref_b), dtype=np.int16)

    n_ok = n_bad = 0
    mism_rows = []
    for _, row in df.iterrows():
        if row['op_type'] != 'Conv' or row['weight_bytes'] == 0:
            continue
        name, addr, nbytes = row['name'], int(row['weight_addr']), int(row['weight_bytes'])
        baddr, bbytes = int(row['bias_addr']), int(row['bias_bytes'])
        info = inits.get(name)
        if info is None or 'weight' not in info:
            print(f'[缺权重] {name} (图中未解析到 weight_quantized)')
            n_bad += 1
            continue
        w = info['weight'].astype(np.int8)
        seg = pack_weight_int8(w, oc_pad=int(row['basic_oc']))
        seg_bytes = seg.nbytes
        if seg_bytes != nbytes:
            print(f'[尺寸不符] {name}: 打包={seg_bytes} CSV={nbytes} (w.shape={w.shape})')
            mism_rows.append((name, 'size', seg_bytes, nbytes, w.shape))
            n_bad += 1
            continue
        ref_seg = ref_w[addr:addr + nbytes]
        match = np.array_equal(seg, ref_seg)
        wbin[addr:addr + nbytes] = seg
        if bbytes > 0:
            if 'bias' not in info:
                print(f'[缺bias] {name}')
                n_bad += 1
                continue
            bq = info['bias'].astype(np.int64)
            # 实证(对拍反推): bias int16 = int32 直接赋值(值域本在 int16 内); oc 补零到 basic_oc
            bpad = int(row['basic_oc']) - len(bq)
            if bpad > 0:
                bq = np.concatenate([bq, np.zeros(bpad, dtype=np.int64)])
            bseg = bq.astype(np.int16)
            if bseg.nbytes != bbytes:
                print(f'[bias尺寸不符] {name}: {bseg.nbytes} vs {bbytes}')
                n_bad += 1
                continue
            ref_bseg = ref_b[baddr // 2 : baddr // 2 + bbytes // 2]
            bmatch = np.array_equal(bseg, ref_bseg)
            ratio = float((bseg == ref_bseg).mean())
            if not bmatch:
                mism_rows.append((name, f'bias match={ratio:.3f}', 0, 0, None))
        else:
            bmatch = True
        if match and bmatch:
            n_ok += 1
        else:
            n_bad += 1
            wratio = float((seg == ref_seg).mean())
            mism_rows.append((name, f'weight match={wratio:.4f}', 0, 0, None))

    print(f'\n===== 逐层结果: OK={n_ok} MISMATCH={n_bad} =====')
    for r in mism_rows[:20]:
        print(' ', r)

    out_w = os.path.join(OUT_DIR, 'weight_nc1hwc0_all_int8.bin')
    out_b = os.path.join(OUT_DIR, 'bias_nc1hwc0_all_int16.bin')
    wbin.tofile(out_w)
    bbin.tofile(out_b)
    print(f'\n写出: {out_w}')
    print(f'写出: {out_b}')
    print(f'weight 全bin一致: {np.array_equal(wbin, ref_w)}')
    print(f'bias   全bin一致: {np.array_equal(bbin, ref_b)}')


if __name__ == '__main__':
    main()
