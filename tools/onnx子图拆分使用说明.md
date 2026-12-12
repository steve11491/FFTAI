# ONNX 子图拆分使用说明（按 YOLO 层级逐层提取）

> 目的：ultralytics 导出的 ONNX 把 C3k2/SPPF/C2PSA 等模块展平成几百个基础算子，
> 整图在 Netron 里难以阅读、也无法单独测试某一层。
> 本工具按 `yolo26n_seaships_arch.yaml` 的层级（model.0~model.23）把整图**逐层拆成独立 ONNX**，
> FP32 与 INT8(QDQ) 两个版本通吃，并用 onnxruntime 逐层数值对拍保证拆分正确。
>
> - 脚本：[extract_onnx_subgraph.py](extract_onnx_subgraph.py)（单层） / [split_onnx_by_layers.py](split_onnx_by_layers.py)（批量）
> - 适用：任何 torch/onnx 导出且节点名带 `/model.N/` 前缀的模型
> - 本仓库实测环境：Windows + Git Bash + Python 3.11 + onnx 1.23 + onnxruntime 1.31

---

## 1. 产出目录结构

```
software/yolov5_software/yolo26/weights/
├── best26n_seaships.pt / .onnx / _int8.onnx     # 源模型 (不动)
├── yolo26n_seaships_arch.yaml                   # 架构层级 (拆分依据)
├── subgraphs/
│   ├── fp32/   model.00_Conv.onnx ... model.23_Detect.onnx + _summary.json
│   └── int8/   model.00_Conv.onnx ... model.23_Detect.onnx + _summary.json
└── figures/    # 架构图与报告 (yolo-diagram / YAML2ModelGraph / show_model_struct 产物)
```

每个子图是**语义完整的独立 ONNX**：权重随图内嵌、边界张量重命名为
`model.N_in` / `model.N_out`（多输入层如 Concat/Detect 保留原名），可直接用 Netron 打开或 ORT 单独推理。

## 2. 快速使用

```bash
# 批量: FP32 全部 24 层 + 数值验证
python tools/split_onnx_by_layers.py \
    --onnx software/yolov5_software/yolo26/weights/best26n_seaships.onnx \
    --out  software/yolov5_software/yolo26/weights/subgraphs/fp32 \
    --pt   software/yolov5_software/yolo26/weights/best26n_seaships.pt --verify

# 批量: INT8 (QDQ) 同样处理
python tools/split_onnx_by_layers.py \
    --onnx software/yolov5_software/yolo26/weights/best26n_seaships_int8.onnx \
    --out  software/yolov5_software/yolo26/weights/subgraphs/int8 \
    --pt   software/yolov5_software/yolo26/weights/best26n_seaships.pt --verify

# 单层 (调试用, 含算子链打印 + ReferenceEvaluator 对拍)
python tools/extract_onnx_subgraph.py \
    --onnx <model.onnx> --module /model.2 --out <sub.onnx> --verify
```

> Git Bash 下 `--module /model.2` 必须加前缀 `MSYS2_ARG_CONV_EXCL='*'`，
> 否则 `/model.2` 会被 MSYS 改写成 `D:/Git/model.2`。
> `--pt` 仅用于给文件命名模块类型（Conv/C3k2/...），没有也可以。

## 3. 拆分规则（两版通用的核心逻辑）

1. **前缀圈定**：节点名以 `/model.N/` 开头的全部算子归入该层。
2. **plumbing 闭包**（QDQ 关键）：
   - 权重反量化节点（如 `model.2.cv1.conv.weight_DequantizeLinear`）**不带 `/model.N/` 前缀**，
     若不收入，子图会缺权重输入。判定规则：Q/DQ/Constant 节点，其输入链只来自
     initializer / 图输入 / 其他 plumbing → 视为"量化搬运"随子图带走；
   - 数据流边界的 Q/DQ（输入来自其他层计算节点）**不收**，保持为子图边界；
   - 子图末端输出反量化（数据输入来自子图内部的 Q/DQ）收入，保证子图输出与原模型同名张量语义一致。
3. **边界重命名**：单输入/单输出的层把边界张量改名为 `model.N_in/out`；内部张量保留原名
   （Netron 里仍能看到 `/model.2/m.0/...` 谱系）。
4. 全部子图经过 `onnx.checker` + shape inference 校验。

## 4. 数值验证（--verify）

onnxruntime 不允许按名直接取中间张量（会报 `Invalid output name`，与图优化无关），
所以采用**探针法**：

1. 克隆原模型，把所有层的边界张量**追加为图输出**（ValueInfo 从 shape inference 复制）；
2. `SessionOptions.graph_optimization_level = ORT_DISABLE_ALL` —— 否则 Conv+SiLU 融合成
   FusedConv、QDQ 折叠，中间张量名消失；
3. 随机图喂入跑**一遍**完整模型，记录全部边界张量真值；
4. 每个子图独立建 session（同样禁优化），喂入记录的输入，输出与真值对拍。

### 实测结果（2026-12-12，随机 640×640 输入）

| 模型 | 拆分 | 验证 | maxdiff |
|---|---|---|---|
| best26n_seaships.onnx (FP32) | 24 层 368 节点 | **24/24 PASS** | 全部 0.00e+00（bit-exact） |
| best26n_seaships_int8.onnx (QDQ) | 24 层 1254 节点 | **24/24 PASS** | 全部 0.00e+00（bit-exact） |

逐层节点数对比（FP32 → QDQ-INT8，Q/DQ 成对插入导致膨胀）：

| 层 | 类型 | FP32 | INT8 | | 层 | 类型 | FP32 | INT8 |
|---|---|---|---|---|---|---|---|---|
| 0/1 | Conv | 3 | 13/11 | | 12/15/18/21 | Concat | 1 | 3 |
| 2/4 | C3k2 | 15 | 55 | | 13/16/19 | C3k2 | 32 | 116 |
| 3/5/7 | Conv | 3 | 11 | | 17/20 | Conv | 3 | 11 |
| 6/8 | C3k2 | 32 | 116 | | 22 | C3k2 | 35 | 101 |
| 9 | SPPF | 9 | 31 | | 23 | Detect | 79 | 243 |
| 10 | C2PSA | 28 | 92 | | 11/14 | Upsample | 1 | 3 |

## 5. 坑清单（本机实测）

| 症状 | 原因 | 处理 |
|---|---|---|
| `--module /model.2` 报"没有找到以 D:/Git/model.2/ 开头的节点" | Git Bash MSYS 路径改写 | 命令前加 `MSYS2_ARG_CONV_EXCL='*'` |
| ORT 报 `Invalid output name: /model.0/act/Mul_output_0` | ORT 不支持按名取任意中间张量（与图优化无关） | 探针法：把边界张量追加为图输出 |
| 禁优化后仍取不到中间张量 | 同上 | 同上 |
| QDQ 模型子图缺权重 | 权重 DQ 节点不带 `/model.N/` 前缀 | plumbing 闭包（脚本已内置） |
| `tar: Cannot connect to D:` | Git Bash 把 `D:\` 当远程主机 | 路径写 POSIX 形式 `/d/...` |

## 6. 相关工具（同仓库）

| 工具 | 用途 | 说明文档 |
|---|---|---|
| show_model_struct.py | pt 层级表 + ONNX 算子按模块重组（文本视图） | `software/yolov5_software/yolo26/show_model_struct.py` |
| yolo-diagram | 模块级架构 SVG | [tools/yolo-diagram使用说明.md](yolo-diagram使用说明.md) |
| YAML2ModelGraph | YAML → 快速主题 SVG | <https://github.com/WangQvQ/YAML2ModelGraph> |

**分工**：拆分子图（本工具）负责"把某层拿出来单独看/单独跑"；
show_model_struct 负责"文本速查整网"；yolo-diagram 负责"出图讲结构"。
做硬件部署/QAT 簇分析时，通常先用文本视图定位层，再拆出该层子图逐算子核对 scale/合并点。
