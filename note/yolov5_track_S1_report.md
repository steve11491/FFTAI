# YOLOv5 轨 S1 阶段报告（软件参考链·精度基线）

日期：2026-11-10 · 状态：S1(a)/S1(a-2)/S1(b) 完成 · S1(b) 判定：**未达 <1% 门槛（-5.4pp），已定位成因，待决策**

## 精度基线总表（官方 val 1750 张，统一 val.py 评估）

| 模型 | mAP50 | mAP50-95 | 相对 FP32 掉点 | 判定 |
|---|---|---|---|---|
| best.pt（PyTorch） | **0.987** | 0.783 | — | 训练基线 ✓ |
| best.onnx（FP32, ORT） | **0.989** | 0.766 | +0.2pp | 导出无损 ✓ |
| model_quant_int.onnx（int8, bins 来源） | **0.935** | 0.623 | **−5.4pp** | ⚠️ 超 1% 门槛 |
| model_quant.onnx（int8, 另一轮校准） | 0.935 | 0.624 | −5.4pp | 与上者几乎全同 |

runs 目录：`yolov5_repo/runs/val/{s1a_baseline_fp32, s1a_onnx_fp32, s1b_int8, s1b_int8_calib2}`

## 掉点结构分析（关键发现）

| 类别 | FP32 mAP50 | int8 mAP50 | 掉点 | 备注 |
|---|---|---|---|---|
| ore carrier | 0.991 | 0.978 | −1.3pp | 正常 |
| general cargo ship | 0.994 | 0.987 | −0.7pp | 正常 |
| bulk cargo carrier | 0.990 | 0.981 | −0.9pp | 正常 |
| container ship | 0.995 | 0.994 | −0.1pp | 无损 |
| **fishing boat** | 0.978 | **0.780** | **−19.8pp（R: 0.937→0.663）** | 小目标，重灾区 |
| passenger ship | 0.976 | 0.889 | −8.7pp | 次重灾 |

- 掉点**高度集中**：4/6 类正常（<1.5pp），损失几乎全部来自 fishing boat（小目标）与 passenger ship
- **两次校准结果全同**（0.935/0.935）→ 掉点不是校准随机性，是量化方案系统性损失：
  ① per-tensor（非 per-channel）；② `reduce_range=True`（int8 有效域砍半，小激活值分辨率受损）；③ 检测头 3 个 conv（model.24/m.0/1/2）本身也被量化——小目标置信度敏感

## 决策点（待用户选择）

- **方案 A（推荐）**：接受 0.935 为**部署 int8 精度天花板**。理由：RTL 验证链本来就必须对现有 bins bit-exact（59/60 已达成），板级 mAP 参照即 0.935；量化损失是历史交付系统的既成属性，不属于本轨验证目标。
- **方案 B（并行实验，成本低）**：重做量化找回精度。RTL 兼容的改进子集：`reduce_range=False`、换校准集（官方 train 1750）、MinMax→百分位校准。**per-channel 不兼容 RTL**（CSV 每层只有一个 scale/shift 槽位）。若 B 有效需重生成 CSV+bins（工具链已具备：export_node_info.py + gen_weight_bias_bin.py）。

## S1 阶段其他交付物

- 模型文件整理 + 说明：`yolov5/模型文件说明.md`（含链条图、sha256 指纹、pre/post 语义）
- bin 导出器重建：`yolov5/gen_weight_bias_bin.py`（59/60 层 bit-exact，仅 model.0 6×6 首层布局待解）
- 数据侧：SeaShips 官方划分 val 就位；VOC→YOLO 标签转换 7000 张（类别序 = best.pt names）

## S3.1 量化参数对齐验证（2026-11-10/11 追加）— 58/60 单一规则，2 个已表征例外

**状态：找到一条统一的拓扑驱动规则，58/60 精确匹配；14/21 两层例外已完全表征（行为相反），判别条件未能从现有数据唯一确定。**

### 规则（"单一用途合并链"）

```
s_out_eff(conv):
  从 conv 输出出发 → Q(own) → DQ →
  若该张量 (a) 只被一个合并算子(Add/Concat)消费 且 (b) 无其他消费者:
      跳到该合并算子输出 → Q(merge_scale) → DQ → 重复
  否则停止
  requant = s_in × s_w / s_out_eff, frexp_int16 → (scale, shift)
```

语义：**requant 目标 = 沿合并链传到下一张真正落存储的张量**；双用途张量（同时被卷积读 + 喂合并链）在自身 scale 物化。58/60 精确（fp 误差 <1e-6 且尾数/移位全等）。

### 实测轨迹

v1 公式反向 0/60 → v1 改正 46/60 → v2（盲取 Concat）53/60 → v3（单一用途 Concat + Add）53/60 → "下一读取点"（走链 bug）46/60 → 修复 + 双用途即停 **58/60**。

### 两个例外（均已逐值表征，非猜测）

| 层 | 拓扑 | 自身 | 合并链终点 | CSV 实际用 |
|---|---|---|---|---|
| 14/conv | 双用途：喂 Resize(15) + Concat(19)，非主导 | 0.0243035 | Concat19=0.0246143 | **Concat19（折叠）** |
| 21/conv | 单用途：仅 Concat(22)，非主导 | 0.0337534 | Concat22=0.0354443 | **自身（保留）** |

两层行为相反，任何"用途数"规则无法同时满足。备选解释（均未验证）：
- 合并伙伴的用途：14 的伙伴 18 单用途→折叠；21 的伙伴 10 双用途（另喂 Resize11）→保留。仅 2 个判别样本，属曲线拟合，不足为凭。
- CSV 生成脚本（失传）对头端 Concat 的特判或次序问题。

### 附带发现

- 每个 Concat 的输出 Q scale == 其输入 scale 的最大者（MinMax 联合校准），"主导输入"的原 scale 天然等于 concat scale。
- C3 链式 Add（如 6/C3 三瓶颈）：中间 Add 输出被下一瓶颈卷积直接读取（存储边界），折叠自然停在各自 Add 的 scale；仅链尾 Add 接 Concat 时穿透到 Concat scale。这一族全部由主规则覆盖。
- 头端 Concat（12/16/22）的 Resize/陈旧分支 scale ≠ concat scale，硬件需在 concat 时重量化（对应 RTL 的 input_scale/chan_wise 通路，未读 RTL 验证）。
- Resize 行的 resize_scale_fp32（0.8574/0.4657）与 14 的 own/concat 比值（0.9874）无关，不构成 14 的解释。

## 下一步

1. ~~用户决策 A/B~~ → 已决策 A（0.935 为部署天花板）
2. S3.2：真网络 golden 重建——golden 直接以 CSV 为契约（scale/shift 列），按 RTL 分块算子库（python_gen）逐层跑 000021 输入，对拍 `psoc/bin_file/ref/layer_output_nc1hwc0_4.bin`（该 ref 的生成脚本同样失传，需重建）
3. S1-1 尾巴：model.0 布局攻坚（channel_expansion 3ch→24ch 语义已定位，是钥匙）
4. S3.1 遗留：折叠判别条件闭环（区分 14/21 两类 conv→Concat；查 Concat22 另一路输入；查 model.4 Concat scale 是否=0.038221）——在需要重生成 CSV 时前置
