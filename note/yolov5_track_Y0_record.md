# YOLOv5 轨 Y0 记录：资产迁移 + 工具链核实 + 数据集就位

日期：2026-11-10 · 状态：Y0 完成

## 1. 版本裁定（旧项目 vs FFTAI）

**FFTAI 为 master**。证据：RTL 时间戳 2024-09-04 vs 旧项目 2024-08-07；
`conv_L1/L2_control` → `convpool_L1/L2_control`（卷积+池化融合演进）；
FFTAI 新增 `single_channel_maxpool` / `single_channel_dwc` / `multi_channel_acc_pool_fifo` / `L1_bias2_raddr_gen`；
yolov5_tb 9 个模型 TB 为旧项目 4 个的超集。
`model.onnx`（sha256 `8fecf140…`）与 `node_info.csv`（`4d7801c0…`）两库完全一致。
**旧项目降级为只读参考，RTL 一律不再从旧项目取。**

## 2. 迁移清单（旧 → FFTAI）

| 源（2024嵌入式rtl-郑文斌） | 目标（FFTAI） | 内容 |
|---|---|---|
| `tb/conv_data/yolov5_whole/{best.pt,best.onnx}` | `software/yolov5_software/yolov5/weights/` | 训练权重 |
| `yolov5_whole/model_{pre,qu,quant,quant_int,quant_pre,quant_post,post}.onnx` | `…/yolov5/quant_chain/` | 量化中间链 7 件 |
| `yolov5_whole/{000003.jpg,000051.jpg}` | `…/yolov5/sample_imgs/` | 样本图 |
| `yolov5_whole/{quan.py,interfence.py,layer_extract.py,layer_dispatch.py,log.txt,node_info.xlsx}` | `…/yolov5/pipe_scripts/` | 量化/切片/推理辅助脚本 |
| `tb/conv_data/opt_param/`（127 文件） | `…/yolov5/opt_param/` | 优化量化参数 |
| `tb/conv_data/*.py`（9 个生成器） | `rtl/rtl_tb/yolov5_tb/python_gen/` | 逐模型 golden 生成器 |
| `tb/quan/`（整目录） | `rtl/rtl_tb/yolov5_tb/quan_tb/` | 重量化单元 TB + golden |
| `tb/sys/conv_L1_control_signed_tb.sv` + `python/generate_conv_L1_control_golden_case1_signed.py` + `python/conv_L1_control_case1_signed/`（14MB） | `rtl/rtl_tb/yolov5_tb/ref_conv_L1_control/` | 控制单元参考 TB（注意：目标模块已改名 `convpool_L1_control`，复用时需适配） |

**未迁移（可再生）**：`model_data_export_signed/`（4.2GB 生成数据）、`quant_file_selu/`（1.2GB）、
`yolov5_whole/infer_output/`（375MB）、`tb/sys/python/ai_acce_*` 数据夹（FFTAI 的 `generate_ai_acce_all_nc1hwc0_*` 生成器可自产）。

## 3. 工具链核实（纠正 P1 旧报告）

- **MATLAB R2017a (9.2.0.538062) 本机可用**，冒烟测试通过
  （`D:\Program Files\MATLAB\R2017a\bin\matlab.exe`，日志 `note/toolcheck/matlab2017a_smoke.log`）。
  P1 报告"MATLAB 不可用、全走 numpy"为过期结论，作废。
- 分工建议：量化链本体保持 Python（torch + onnxruntime，R2017a 无 ONNX 导入能力）；
  **MATLAB 用于数值对拍（compare_*.m 复跑）、画图与 FFT 轨既有脚本复用**；numpy 作为第二参考实现。

## 4. SeaShips 数据集就位

- 原地址失效（302 → LIESMARS 首页）。改从 HF 镜像下载完整包，字节数与源清单精确一致（1,230,876,064 B）。
- 位置：`software/yolov5_software/yolov5/val/seaships_7000/`
  （`JPEGImages/` 7000 张、`Annotations/` 7000 个 XML、`ImageSets/Main/` 官方划分 **train 1750 / val 1750 / test 3500**）。
- 抽查：旧 val 子集 1050 张中的 000003 / 000021 / 002550（psoc 板级输入张量对应图）全部在库 ✓。
- ⚠️ 决策点：旧项目 val 用 1050 张自定义子集；Y5 板级 mAP 建议改用**官方 val.txt（1750）**，
  与量化基线（S1b）同集对比，避免基线漂移。

## 5. 下一步（Y1 软件参考链）

见对话记录《YOLOv5 软件端全流程与判据》：S1 量化链复现 → S2 bin 导出核对 → S3 golden 整数真值链，
全部 bit-exact 判据通过后才进入 Y2 单元级 RTL 仿真。
