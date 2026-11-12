#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""SeaShips VOC XML → YOLO txt 标签转换（服务器端运行）
类别序与 best.pt 一致（保证与 v5 基线可比）:
0 ore carrier / 1 general cargo ship / 2 bulk cargo carrier
3 container ship / 4 fishing boat / 5 passenger ship
"""
import glob
import os
import xml.etree.ElementTree as ET

NAMES = ['ore carrier', 'general cargo ship', 'bulk cargo carrier',
         'container ship', 'fishing boat', 'passenger ship']
C2I = {n: i for i, n in enumerate(NAMES)}

# zip 解压后无顶层目录: Annotations/ImageSets/JPEGImages 直接位于 BASE 下
BASE = os.path.expanduser('~/yolo26_seaships')
ROOT = BASE
LAB = os.path.join(BASE, 'labels')
os.makedirs(LAB, exist_ok=True)

n_ok, n_empty, bad = 0, 0, []
for xf in sorted(glob.glob(os.path.join(ROOT, 'Annotations', '*.xml'))):
    t = ET.parse(xf); r = t.getroot()
    W = int(r.find('size/width').text); H = int(r.find('size/height').text)
    lines = []
    for obj in r.findall('object'):
        nm = obj.find('name').text.strip()
        if nm not in C2I:
            bad.append((os.path.basename(xf), nm)); continue
        bb = obj.find('bndbox')
        x1, y1, x2, y2 = (float(bb.find(k).text) for k in ['xmin', 'ymin', 'xmax', 'ymax'])
        lines.append(f"{C2I[nm]} {(x1+x2)/2/W:.6f} {(y1+y2)/2/H:.6f} {(x2-x1)/W:.6f} {(y2-y1)/H:.6f}")
    with open(os.path.join(LAB, os.path.splitext(os.path.basename(xf))[0] + '.txt'), 'w') as f:
        f.write('\n'.join(lines))
    n_ok += 1
    if not lines: n_empty += 1

print(f'转换 {n_ok} 个标签（空 {n_empty}），未知类 {len(bad)}: {bad[:3]}')

# 符号链接 images 目录 + 生成官方划分列表（yolo 格式）
img_link = os.path.join(BASE, 'images')
if os.path.lexists(img_link):                 # lexists: 悬空链接也算存在
    if not os.path.isdir(os.path.realpath(img_link)) or os.path.islink(img_link):
        os.remove(img_link)                   # 清掉旧悬空链接
if not os.path.lexists(img_link):
    os.symlink(os.path.join(ROOT, 'JPEGImages'), img_link)
for split in ['train', 'val', 'test']:
    with open(os.path.join(ROOT, 'ImageSets', 'Main', f'{split}.txt')) as f:
        ids = [l.strip() for l in f if l.strip()]
    with open(os.path.join(BASE, f'{split}.txt'), 'w') as f:
        f.write('\n'.join(f'./images/{i}.jpg' for i in ids))
    print(split, len(ids))
print('DONE')
