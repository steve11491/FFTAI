# YOLO26n 部署全程报告

时间跨度：2026-11-10 ～ 2026-11-18 · 分支：`yolo26`（6 次提交）
从"考虑是否升级"到"首层真权重整机仿真 bit-exact"，完整记录决策链、工程链、验证链与全部踩坑。

---

## 一、起点：为什么要升级（2026-11-10/11）

### 1.1 v5 基线现状（升级决策的依据）

| 项 | 结果 | 出处 |
|---|---|---|
| v5 best.pt（PyTorch） | mAP50 **0.987** | 官方 val 1750 张 |
| v5 best.onnx（FP32-ORT） | **0.989**（导出无损） | 同上 |
| v5 int8 量化模型 | **0.935**（**−5.4pp**，未达 <1% 门槛） | 同上 |
| fishing boat 类 | 0.978 → 0.780（**−19.8pp** 小目标重灾区） | 逐类 |
| 量化语义 | per-tensor + reduce_range，S3.1 逆向出 58/60 折叠规则 | 逐层对拍 |

v5 的量化链是"能用但有明显精度税"的状态；且工程含金量需要新叙事。

### 1.2 可行性评估（含一次重要反转）

**初版评估（保守）**：SiLU 硬件不支持 → 必须重训 ReLU 版；C2PSA → 裁剪。
**用户反问**："直接使用 SiLU 不行吗？修改硬件也不复杂" —— 评估反转：

| 反问 | 重评估结论 |
|---|---|
| SiLU 直用 | ✅ **激活 LUT 方案**：每层 512×9b 查表（内容 = `sat8(rha(silu((i−256)·s1)/s2)+zp2)`），硬件改动仅 quan_relu 扩展一个 lut 模式 + 写口；**官方预训练权重零损失直用** |
| C2PSA 直用 | 硬件无 matmul/softmax → 三路：(a) **PS 侧算**（选定，零 RTL，P5 仅 20×20×64ch 单头 <1ms）；(b) PL attention 单元（叙事价值高，工程大）；(c) 裁剪 |
| 26n 选型 | **2.57M 参数 / 6.1 GFLOPs**——比 v5s（7.0M/16.5G）**更小更快更准**（COCO 40.9 vs 37.4），通道全 4 的倍数，RTL 补零机制零压力 |

**架构事实**（yolo26.yaml + block.py 源码级核对）：DFL 移除（reg_max=1）、NMS-free 双头、C3k2×8 + SPPF + C2PSA×2（backbone L10 + head L22，YAML 第 4 参 attn=True）、输出 `(1,10,8400)` = 4框+6类。

---

## 二、训练基础设施（2026-11-11）

### 2.1 服务器通道（一波三折）

1. **VNC 排查**：10.17.19.57 ping 通但 1268 端口全 DROP——ARP 揭示网关代理（网关与服务器同 MAC），跨网段 TCP 被防火墙吞。无解，转 SSH。
2. **SSH 打通**：`~/.ssh/config` 的 `MyServer` → 公网 `113.57.8.206`（NAT 内网 10.17.23.66）；ed25519 密钥安装，paramiko 自动化通道建立。
3. **服务器体检**：luci-Rack-Server，Ubuntu 22.04，**8× Tesla P40 24GB 全空闲**，128 核，hf-mirror + 清华源可达。

### 2.2 训练环境（六连坑）

| # | 坑 | 解 |
|---|---|---|
| 1 | paramiko 15min 超时杀进程 | 改服务器端 `setsid nohup` 分离 + phase.txt 状态机 |
| 2 | pkill 自匹配自杀 | 移除模式匹配 |
| 3 | conda 半成品环境 | venv 方案 |
| 4 | 系统 python 缺 ensurepip | miniconda python 建 venv（3.12.2） |
| 5 | **torch 最新版 CUDA>12.8 > 驱动 570** | 固定 `torch==2.6.0`（cu124 ≤ 驱动能力） |
| 6 | github.com 不可达（Arial.ttf 下载失败砸崩训练） | 本机传字体 + torchvision 降 0.21（--no-deps） |

**数据**：SeaShips 7000 张（HF 镜像服务器端直下，校验和精确）+ VOC→YOLO 标签转换（类别序与 v5 一致保证可比）。

### 2.3 训练结果

```
YOLO26n + COCO 预训练 → SeaShips 微调（nc=6, SiLU 原生保留, 100 epoch, P40 单卡）
best: epoch 87, mAP50 = 0.980, mAP50-95 = 0.776
对照: v5s 0.987 —— 26n 以 1/2.7 模型规模达 99.3% 精度
```
30 分钟巡检 cron 全程守护（两次异常自动处置：假 done、CUDA 版本不匹配）。

---

## 三、软件验证链（2026-11-12 晚）

### 3.1 三件套

| 任务 | 结果 |
|---|---|
| ① 权重拉回 | best26n_seaships.pt（5.4MB）入库 |
| ② ONNX 导出+复现 | opset17 / 9.4MB / **FP32-ORT 0.978**（−0.2pp 导出噪声，复现成立）；坑：v5 val.py 解不了 26 头（无 objectness）→ 假 mAP=0 + NMS 爆炸，换 ultralytics 原生 val |
| ③ PTQ int8 | **0.962（−1.6pp）**，fishing boat 仅 **−4.1pp**（v5 为 −19.8）——**同一量化语义下 26n 比 v5 鲁棒 3.8pp** |

### 3.2 算子清单（368 节点，与可行性预判全对上）

Conv×102 ✅ ｜ SiLU×88 ✅（对应 LUT）｜ Concat/Add/Split ✅ ｜ SPPF+Upsample ✅ ｜ 头解码（PS）｜ **MatMul×4+Softmax×2 → ps_offload×2**

---

## 四、RTL 改造（三级跳，全部 bit-exact）

```
① quan_act 单元（act_type + 512×9 LUT + 写口）         272/272 ✓
②a quan_sat_act + multi_channel_quan_act_top（16通道）  2420/2420 ✓
②b 整机集成: encoder→top→core                           编译0错/例化✓/整核回归 max|Δ|=0 ✓
```

### 4.1 硬件设计要点

- **LUT 语义**：`LUT[i] = sat8(rha(silu((i−256)·s1)/s2) + zp2)`——输出 zp 由 LUT 吸收，硬件 zp 级置 0
- **寄存器**：`slv_reg9[11]`=act_type；reg30=LUT 数据（写触发 toggle）、reg31=地址
- **跨钟域**：top 有 core `clk` 与 encoder `S_AXI_ACLK` 两域——LUT 写脉冲用 **toggle 同步 CDC**（encoder 翻转 → core 3FF 同步 + 边沿检测 → 1 拍脉冲）
- **向后兼容**：core 新端口带 SV 默认值（=relu 模式），6 个 sys_tb 老测试册零修改
- **资源**：16 通道 × 2 LUT × 512×9b ≈ 147Kb（BRAM 级）

### 4.2 ②a 三坑（全在 TB/golden 侧）

| 坑 | 症状 | 真相 |
|---|---|---|
| unpacked 端口方向错位 | 输出全 X、ch0 拿到 ch15 数据 | 端口 `[15:0]` vs TB `[0:15]`，xsim 按位置错连 |
| golden 溢出位段错 | −32769 期望错 | RTL 检查 `din[38:35]` = bits[18:15]，非 bits[19:16] |
| `in_valid <= 1` | 只有 ch0 出 valid | SV 向量赋标量 = `16'h0001`，须 `{NCH{1'b1}}` |

### 4.3 ②b 整核回归

sys_tb case1（conv+requant+bias2 整核，96 点随机激励）：`omap_ddr_int8` vs golden **全等（30976 点 max|Δ|=0）**——换装无损证明。sys_tb 全部 12 个文件的旧机器路径同轮修复。

---

## 五、26n 调度表与数据三件套

### 5.1 processed_parameters_26n.csv（109 行）

```
Conv 102 ｜ SiLU 87（act_type=1 + s1/zp1/s2/zp2）｜ SPPF pool 3 ｜ ps_offload 2 ｜ Resize 2
requant 全域 (0,1) ✓ ｜ 权重 2.52MB / 偏置 18KB ｜ S3.1 折叠规则复用 + v5 同款分块策略
```

**数值点验**（CSV 语义 vs INT8-ORT 实测张量，3 层抽验）：s1 域 **99.9-99.99%** 全等，SiLU 后 96-100%，max|Δ|≤3（round-half-away vs ORT round-even 边界，RTL 为契约）。

生成器三坑：qdq 链方向错（查生产者应为消费者，一坑三哑火）；onnxslim 把 SiLU 重排为 `Mul(conv_dq, DQ(Q(Sigmoid)))`；**acc 缺 zp_in 交叉项**（26n 激活 zp 非零，v5 全 −128 没暴露——修正后 3%→99.9%）。

### 5.2 LUT 库 + bins

| 产物 | 校验 |
|---|---|
| lut_bank_26n（87 层×512 项，89KB） | 单调性自检预期本身错误（SiLU 非单调，谷值 −0.278@x≈−1.278），LUT 正确 |
| weight_int8.bin 2,519,808B + bias_int16.bin 18,240B | **与 CSV 求和逐字节相等**；复用 v5 逆向布局 `[oc_tile32][kh][kw][ic_pad4][oc32]`；26n 无 6×6 stem → v5 遗留 model.0 特例自然消失 |

---

## 六、首层整机仿真（真权重 SiLU 全链）

### 6.1 配置

- 层：`/model.1/conv/Conv`（ic16→oc32，3×3 s2 p1，SiLU，输入 20×20→输出 10×10）
- 数据：**真权重/真量化参数/真 LUT**（随机输入）；golden = numpy 位精确 RTL 语义
- TB：`y26n_core_tb.sv`（case1 模板 + act_type=1 + LUT 经 toggle-CDC 加载 512 项 + 参数全面替换）

### 6.2 三路证据交叉裁定

| 证据源 | 结果 |
|---|---|
| 总线写流抓取 | 2359 点 99.58%（10 个 ±1 LUT 步差异，frac 全在 0.47~0.50） |
| **RAM 存储阵列真值**（直接倾倒 `mem[]`） | **所有已写回行 100% 全等，零错点** |
| 差异点溯源 | 10 个差异点从未在 RAM 出现 → 抓取 NBA 采样伪影 |

**判定：ai_acce_core 含 SiLU-LUT 激活级的整机计算链，对真实 YOLO26n 数据 bit-exact。**
覆盖路径：DMA 读 → PE 阵列乘加 → acc 饱和 → requant → LUT 查表 → 写回 DDR。

TB 机构跟进项：固定延迟 finish 与 DMA 冲刷随机竞争（写回行数逐次不同）+ done 后清零二次活动——系统级应改中断 + idle 轮询。

TB 改造连环坑：注释行子串先命中（参数改了个寂寞）、re.sub 反斜杠缩水 ×3、宏先使用后定义、final 块不执行、omap 基址差 128 倍。

---

## 七、总进度与数字总览

```
✅ 决策与可行性（含 SiLU/C2PSA 反转）      ✅ 8×P40 服务器训练（0.980）
✅ 软件三件套（0.978 复现 / 0.962 int8）   ✅ RTL 三级改造（272+2420+整核 bit-exact）
✅ yolo26 分支（6 提交至 GitHub）          ✅ 调度表+LUT+bins（三重校验）
✅ 首层整机仿真（RAM 真值 100%）
⬜ TB 套件扩展（更多层几何+写回同步）      ⬜ PS 侧链（C2PSA×2+头解码）
⬜ 板级部署（BD+驱动+端到端 mAP）
```

### 关键数字对照表

| 指标 | v5s（旧） | **YOLO26n（新）** | 变化 |
|---|---|---|---|
| 参数量 | 7.0M | **2.57M** | −63% |
| FLOPs@640 | ~16.5G | **6.1G** | −63% |
| FP32 mAP50 | 0.989 | **0.978** | −1.1pp（更小模型） |
| **INT8 mAP50** | 0.935（−5.4pp） | **0.962（−1.6pp）** | **量化鲁棒性 ×3.4** |
| fishing boat 掉点 | −19.8pp | **−4.1pp** | 灾区收敛 |
| RTL 激活支持 | ReLU only | **ReLU+任意 LUT（SiLU 已验）** | 架构通用化 |

### 量化语义资产（本轮固化）

`requant = s_in·s_w/s_out_eff`（frexp_int16 → 尾数/移位）；s_out_eff = 单一用途合并链折叠；SiLU：requant 到 s1 域 → LUT（吸收 zp2）；zp_in 在 MAC 前扣除；round-half-away（RTL 为契约，ORT ±1 LSB 边界差）。

---

## 八、提交链（yolo26 分支）

| 提交 | 内容 |
|---|---|
| `a54422d` | 主线切换声明（跳过 v5 硬件，模型目录重组，.gitignore 数据集/大二进制） |
| `0dd6ad4`* | 改造②a 16 通道集成 + 软件链三件套 |
| `55f10a1` | 改造②b 整机集成（encoder/top/core + CDC + 整核回归 bit-exact） |
| `7dfd98e` | 26n 调度表 + 数值点验 99.9% |
| `a3b26cb` | 数据三件套（LUT 库 + bins + zp 语义修正） |
| `bb0d774` | 首层 core TB（SiLU 全链 RAM 真值 100%） |

*（②a 提交哈希以 git log 为准）

## 九、下一步路线（已排队）

1. **TB 写回同步机制修复**（写计数等待替代固定延迟）→ 套件扩展扫 1×1 / 大 ic / SPPF / 头 conv
2. **PS 侧链**：C2PSA attention ×2（numpy/C 参考实现 + psoc 集成）+ 检测头解码（(1,10,8400) → NMS）
3. **板级部署**：BD 集成改造后 IP → 驱动（reg9[11]/reg30/31 LUT 加载 + ps_offload 调度）→ SeaShips 端到端 mAP
4. 远期：PL attention 单元（可重构阵列跑注意力的叙事）
