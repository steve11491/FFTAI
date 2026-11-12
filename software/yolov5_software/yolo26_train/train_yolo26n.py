#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""YOLO26n SeaShips 微调（COCO 预训练 → nc=6）
保持 SiLU 原生激活（RTL 侧将用激活 LUT 方案适配，见 note/yolo26_migration_feasibility.md）
运行: conda activate yolo26 && python train_yolo26n.py [GPU编号]
"""
import sys
from ultralytics import YOLO

gpu = sys.argv[1] if len(sys.argv) > 1 else '0'

model = YOLO('yolo26n.pt')   # COCO 预训练（首次自动下载）
results = model.train(
    data='/home/user002/yolo26_seaships/seaships.yaml',
    epochs=100,
    imgsz=640,
    batch=64,
    device=gpu,
    project='runs/seaships',
    name='yolo26n_relu_free_silu',
    patience=30,
    workers=8,
    seed=0,
    # 与 v5 基线可比性: 同数据同划分; SiLU 保留
)
print('训练完成 best:', model.trainer.best)
