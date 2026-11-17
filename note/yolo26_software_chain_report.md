# YOLO26n 软件链三件套完成报告（2026-11-12 晚）

## ① 权重拉回 ✅
`yolo26/weights/best26n_seaships.pt`（5.4MB, 2.39M 参数）+ `results.csv`

## ② ONNX 导出 + ORT 复现 + 算子清单 ✅

- 导出：opset17 + onnxslim，9.4MB，输出 `(1,10,8400)`（4框+6类，无 DFL/objectness）
- **FP32-ORT mAP50 = 0.978**（torch 0.980 的 −0.2pp 导出噪声，复现成立）
- **坑**：v5 val.py 解不了 26 头（无 objectness）→ mAP=0 + NMS 1233ms；换 ultralytics 原生 val 即正常
- 算子清单（368 节点）：

| 算子 | 数量 | RTL 状态 |
|---|---|---|
| Conv | 102 | ✅ 已支持 |
| Sigmoid+Mul (SiLU) | 88+90 | ✅ **quan_act LUT 已验证（2420/2420）** |
| Concat / Add / Split | 23/22/11 | ✅（Split=纯寻址） |
| MaxPool (SPPF) / Resize | 3/2 | ✅ |
| Reshape/Transpose/Slice/Sub/Div（头解码） | 21 | PS 侧（后处理） |
| **MatMul×4 / Softmax×2（C2PSA 注意力）** | 6 | ❌ → **PS 侧承担**（注意在主干 L10，非尾部：调度需支持"中段 PS 卸载"层类型） |

## ③ PTQ int8 量化 ✅（v5 同款语义：QDQ/per-tensor/QInt8/reduce_range，校准 train 300 张）

| 指标 | FP32-ORT | **INT8** | 掉点 | v5 对照 |
|---|---|---|---|---|
| mAP50 | 0.978 | **0.962** | **−1.6pp** | v5 掉 5.4pp |
| mAP50-95 | 0.770 | 0.680 | −9.0pp | v5 −14.3pp |
| **fishing boat mAP50** | 0.970 | **0.929** | **−4.1pp** | v5 **−19.8pp** |
| container ship | 0.994 | 0.993 | −0.1pp | — |
| ore carrier | 0.981 | 0.962 | −1.9pp | — |
| passenger ship | 0.977 | 0.959 | −1.8pp | — |

**结论**：同一量化语义下 26n 比 v5s 掉点少 3.8pp，fishing boat 灾区从 −19.8pp 收敛到 −4.1pp——26n 对 per-tensor 量化显著更鲁棒。INT8 模型 3.0MB。

## 文件

- `yolo26/weights/best26n_seaships.onnx`（FP32）/ `best26n_seaships_int8.onnx`（INT8）/ `best26n_seaships.pt`
- `yolo26/quant_26n.py`（量化脚本，排除 C2PSA 注意力簇 + 头解码簇共 50 节点）

## 下一步（RTL 侧对接）

1. ②b：instr_encoder act_type 位 + core 换装 + LUT DMA（RTL 已备好）
2. C2PSA 中段 PS 卸载的调度层类型设计（CSV 加 ps_offload 行类型）
3. 26n 层几何 TB 套件（102 conv 层调度表生成）
