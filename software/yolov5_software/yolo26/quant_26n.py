#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
quant_26n.py — YOLO26n PTQ int8 量化（复刻 v5 链语义：QDQ/per-tensor/QInt8/reduce_range）
校准: SeaShips 官方 train 1750 张（cv2 直接 resize 640, /255, NCHW — 同 v5 链预处理）
排除: C2PSA 注意力簇(MatMul/Softmax) + 检测头解码簇(输出附近的 Sub/Div/Slice/Mul/Reshape/Transpose)
输出: weights/best26n_seaships_int8.onnx
"""
import os
import numpy as np
import cv2
from onnxruntime.quantization import (quantize_static, CalibrationDataReader,
                                      QuantFormat, QuantType)

BASE = r'D:\project_PLF\FFTAI\software\yolov5_software\yolo26'
SRC = os.path.join(BASE, 'weights', 'best26n_seaships.onnx')
DST = os.path.join(BASE, 'weights', 'best26n_seaships_int8.onnx')
IMG_DIR = r'D:\project_PLF\FFTAI\software\yolov5_software\yolov5\val\seaships_voc\images'
CALIB_N = 300          # 校准子集（v5 链用 1050，300 已足够 MinMax 稳定）
N_EXCLUDE_TAIL = 60    # 输出侧解码簇按图序排除的节点数（先扫描确定）

import onnx
m = onnx.load(SRC)
node_names = [n.name for n in m.graph.node]

# 定位排除簇: ① 含 MatMul/Softmax 的 C2PSA ② 检测头尾部(最后的 Sub/Div/Slice 及其后的 Mul/Reshape/Transpose/Concat)
excl = set()
# 找 head 起点: 最后一个 MaxPool(SPPF) 之后到 MatMul 之后到输出——简化: 从第一个 MatMul 起, 所有 MatMul/Softmax 排除
# 以及输出前 40 个节点里的非 Conv/Relu 簇
first_mm = next(i for i, n in enumerate(m.graph.node) if n.op_type == 'MatMul')
for i, n in enumerate(m.graph.node):
    if n.op_type in ('MatMul', 'Softmax'):
        excl.add(n.name)
# 尾部解码簇: 图序最后 N 个节点中非(权重承载)算子全排除(保留 conv——尾部无 conv)
for n in m.graph.node[-N_EXCLUDE_TAIL:]:
    if n.op_type != 'Conv':
        excl.add(n.name)
# C2PSA 区段: first_mm 前后 ±3 个 conv 之外的 qkv/proj conv 保留量化, 但 attention 内 Mul(门控)排除
for n in m.graph.node:
    if n.op_type == 'Mul' and any(('attn' in i or 'qkv' in i) for i in n.input):
        excl.add(n.name)
excl = sorted(excl)
print(f'排除 {len(excl)} 节点 (MatMul/Softmax/尾解码/注意力门控)')

class Reader(CalibrationDataReader):
    def __init__(self):
        self.files = sorted(os.listdir(IMG_DIR))[:CALIB_N]
        self.idx = 0
    def get_next(self):
        while self.idx < len(self.files):
            f = self.files[self.idx]; self.idx += 1
            img = cv2.imread(os.path.join(IMG_DIR, f))
            if img is None: continue
            img = cv2.resize(img, (640, 640), interpolation=cv2.INTER_LINEAR)
            x = img.transpose(2, 0, 1)[None].astype(np.float32) / 255.0
            return {'images': x}
        return None

quantize_static(SRC, DST, Reader(),
                quant_format=QuantFormat.QDQ,
                per_channel=False,
                nodes_to_exclude=excl,
                reduce_range=True,
                activation_type=QuantType.QInt8,
                weight_type=QuantType.QInt8)
print('量化完成:', DST, os.path.getsize(DST), 'bytes')
