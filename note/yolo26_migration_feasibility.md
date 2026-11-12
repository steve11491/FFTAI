# YOLO26 迁移可行性评估

日期：2026-11-11 · 评估对象：YOLO26（Ultralytics，2026-01 发布）→ 本 AI 引擎 RTL
来源：[官方文档](https://docs.ultralytics.com/models/yolo26)、[yolo26.yaml](https://github.com/ultralytics/ultralytics/blob/main/ultralytics/cfg/models/26/yolo26.yaml)、[arXiv 2606.03748](https://arxiv.org/abs/2606.03748)、[发布页](https://www.ultralytics.com/yolo/yolo/yolo26)

## 一、YOLO26 架构事实（来自官方 YAML）

```
backbone: Conv(3,3,s2)→Conv(3,2)→C3k2→Conv(3,2)→C3k2→Conv(3,2)→C3k2→Conv(3,2)→C3k2→SPPF→C2PSA
head:     Upsample/Concat PANet → 3×C3k2 → Detect(P3/P4/P5)
关键设定: reg_max=1（DFL 移除）、end2end=True（NMS-free 双头）、激活默认 SiLU（ultralytics 惯例）
规模: 26n=2.57M/6.1G · 26s=10.0M/22.8G · 26m=21.9M/75.4G FLOPs
```

## 二、算子级对照（硬件能力 = CSV 65 层调度所证明的集合）

| YOLO26 算子 | 本硬件 | 判定 |
|---|---|---|
| Conv 3×3 / 1×1（含 stride-2） | ✅ 60 层已调度 | 直接支持 |
| C3k2（conv+Add 残差+Concat+**Split**） | ✅ Add=bias2 融合、Concat 已支持；Split 为纯寻址 | 调度层适配 |
| SPPF | ✅ model.9 已实现 | 直接支持 |
| Upsample nearest×2 / Concat / Add | ✅ Resize 行 + PANet 已验证 | 直接支持 |
| **Detect 头（reg_max=1，无 DFL，无 softmax）** | ✅ 头部 1×1 conv PL 做、解码 PS 做 | **比 v5 头更简单** |
| **C2PSA（位置注意力）** | ❌ Sigmoid/注意力加权硬件无 | **需裁剪**（YAML 删 L10，自训版可做）或 PS 侧算 |
| **SiLU 激活** | ❌ 硬件仅 ReLU（本工程 v5 即 ReLU 特训版） | **必须 ReLU 重训** |

## 三、三级判定（2026-11-11 修订：撤回"必须 ReLU 重训"——硬件修改被接受后结论反转）

### 修订依据（本机实测）

- **YOLO26n 本机构造成功**：24 层 / 2.57M 参数，模块分布 `{C3k2×8, SPPF×1, C2PSA×1, Upsample×2, Concat×4, Detect×1}`，ultralytics 包直接支持
- **通道几何对 RTL 零压力**：全网络通道均为 4 的倍数；16ch 瓶颈层走 oc 补零到 32（检测头 33→64 已有先例）
- Conv 默认激活 = SiLU（act=True）；block.py 源码确认 C2PSA 内部 = 1×1 conv + Split + PSABlock{Attention(qkv 1×1 + **QK^T matmul + softmax** + V·attn matmul + **3×3 depthwise pe** + proj 1×1) + FFN(1×1→2c→1×1)} + Concat + 1×1

### 硬点① SiLU：直用可行（方案=激活 LUT），撤回重训要求

RTL 现状（quan_relu.sv 已核）：`quan_scale_shift_round → data_sat_comb → +zp → relu 截断`。SiLU 插入点明确：requant 之后接 **256 项 int8→int8 LUT**（每层按其 s_in/s_out 预计算 `round(silu(x·s_in)/s_out)`，PS 生成、256B/层经现有 DMA 通道下发）。改动面：quan_relu 增加 lut 模式（~百行）、instr_encoder +1 配置位、CSV +act 列、golden 生成器 +silu 函数。**收益：官方 COCO 预训练权重直接 SeaShips 微调，激活零精度损失**。代价：SiLU 层激活域从非负（zp=−128）变带符号（zp=0），量化链/折叠语义随之适配（公式已含 zp 项，机制现成）。工作量约 1 周（RTL+TB+工具链）。

### 硬点② C2PSA：不能零改动直跑，但有三条现实路径

PL 缺的算子：QK^T 与 V·attn 两个 **matmul**、**softmax**、以及 reshape/transpose 数据重排。路径按成本：
- **(a) PS 侧算（推荐首选，零 RTL）**：26n 的 C2PSA 在 P5（20×20、64ch、单头），ARM 上两次 400×32 matmul + softmax <1ms；DMA 搬运机制现成（psoc 后处理先例）。部署切分=backbone/neck 在 PL，C2PSA 在 PS。
- **(b) PL attention 单元（真改硬件，工程可控）**：PE 阵列本就是 16×16 GEMM（FFT 模式已证明可重构）；softmax 可由 compare-tree（maxpool 已有）+ exp-LUT + 加法树 + frexp 除法组合。属全新 IP，工作量 > SiLU LUT 一个量级，但架构叙事价值高（可重构阵列跑注意力）。
- **(c) 裁剪**：精度换简单，最后手段。

### 资源可行性：26n 为最优移植对象 ✅

| | 当前 v5s 部署 | YOLO26n | YOLO26s |
|---|---|---|---|
| 参数 | 7.0M | **2.57M** | 10.0M |
| FLOPs@640 | ~16.5G | **6.1G** | 22.8G |
| COCO mAP | 37.4 (v5s) | **40.9** | 48.6 |
| conv 层数 | 60 | ~90 | ~110 |

**26n 比当前部署模型更小更快更准**——计算量 −63%，硬件 102.4 GOPs 峰值下帧率余量更大，DDR 权重传输减半。P3 特征图 80×80×128 与现部署同量级，RAM 深度参数化可容纳。

### 战略可行性：**现在不换，作为第二阶段演示** ⚠️

- 当前 v5 链是 RTL 验证的**参照载体**（Y2 刚起步、S3.2/model.0 未完）。中途换模型 = 在未验证的硬件上跑未验证的工具链，双重未知，验证体系作废重来。
- 评审价值排序：可重构 PE 阵列 + FFT/CNN 双模 + **完整验证方法论** 是核心含金量；"跑得动 SOTA" 是加分演示而非主体。
- YOLO26 的 edge-first 定位（CPU 推理快 43%）与本项目 FPGA 边缘加速叙事契合；DFL-free + NMS-free 头让 PS 侧后处理比 v5 更轻——**故事性好**。

## 四、建议路径

```
现在:      完成 v5 验证闭环（Y2 → S3.2 → 系统级）          ← 不动摇
第二阶段:  [若时间允许] YOLO26n 移植演示
           ① ReLU 版 26n（裁 C2PSA）SeaShips 重训          1~2 天(需GPU)
           ② S3.1 折叠规则闭环（14/21）                    1~2 天 ← 前置必做
           ③ PTX 量化 + CSV/bins/golden 重建（工具链已具备大半）2~3 天
           ④ model TB 扩展 + RTL 回归                      1~2 天
```

## 五、若采纳的下一步动作（按序）

1. GPU 资源确认 + SeaShips 上 ReLU-26n 训练（可立即开始，与 RTL 验证并行，互不阻塞）
2. S3.1 14/21 判别闭环（读 RTL 调度代码裁决）
3. 新模型导出 onnx → 算子清单核对（本报告第二节表格逐项打勾）
