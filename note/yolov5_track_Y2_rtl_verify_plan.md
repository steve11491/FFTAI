# Y2 RTL 级模块验证计划（YOLO 轨）

日期：2026-11-11 · 前置：S1 基线完成（0.935）、S3.1 量化语义解析（58/60）
仿真器：Vivado xsim **2022.2**（`D:/Vivado2022/Vivado/2022.2/bin/`，FFT 轨同款已验证可用）；备选 2018.3

## 一、RTL 分层（rtl/rtl_src，YOLO 相关 8 层）

| 层 | 目录 | 模块 | 角色 |
|---|---|---|---|
| L0 基础件 | fifo/ memory/ | sync/async/multi_port_fifo, axi_ram, 单/双口RAM/ROM | 仿真替换件+片上缓存 |
| L1 ALU | src/alu | mult_8bit_dual, dual_mac, **pe_array_col/rect(_select)**(16×16 PE), add/split_add 树, data_sat/cut, weight_pingpong_regfile | 乘加算术核 |
| L2 数据通路 | src/mem | linebuffer(±control, multi_channel), ram_imap/omap/weight/bias(2), pingpong_ram ×2 | 片上特征图/权重存储与滑窗 |
| L3 量化 | src/quan | **quan_scale_shift_round**(重量化), quan_relu/sat_relu, input_scale, bias2_quan, multi_channel_quan_relu_top | S3.1 已解析的硬件量化语义 |
| L4 池化/DWC | src/pool, src/acc | compare_tree, split_add_tree(均值池), single_channel_maxpool, single_channel_dwc, multi_channel_acc_pool_fifo | SPPF/深度卷积 |
| L5 控制 | src/control | convpool_L1/L2_control, L1_{imap,weight,bias,omap,bias2}_*_addr_gen, L2todma/L2toL1, configurable_shift_reg | 分块调度（CSV basic_* 参数的硬件实现） |
| L6 DMA | src/dma | dma_{imap,omap,weight,bias,bias2}, burst_gen ×3, axi_full_interface(_top) | AXI 突发传输 |
| L7 系统 | src/sys | **ai_acce_core**(数据通路集成), ai_acce_instr_encoder(寄存器译码), **ai_acce_top**(AXI-Lite+4×AXI-Full) | 整机 |

（src/mdc、src/fft 为 FFT 轨，已由 Test#1~#7 覆盖，不在本计划内）

## 二、验证矩阵（层 → TB → 数据 → 期望 → 判定标准）

**统一判定标准：整数数据通路，RTL 输出 vs golden 逐元素 bit-exact（0 mismatch），无容差。**

### 阶段 Y2.1 — 量化单元（最先跑，数据现成）

| TB | DUT | 输入 | 期望 | 状态 |
|---|---|---|---|---|
| quan_tb/quan_scale_shift_round_tb | quan_scale_shift_round | quan_b1/b2_int8/16.txt（库内现成） | quan_expected1/2_*.txt | ✅ 仅需改 1 处路径 |
| quan_tb/multi_channel_quan_relu_top_tb | multi_channel_quan_relu_top | 同上目录 | 同上 | ✅ 同上 |

### 阶段 Y2.2 — 整核功能（ai_acce_core 级，随机激励）

| TB | 覆盖算子 | 输入 | 期望 | 状态 |
|---|---|---|---|---|
| sys_tb/ai_acce_all_signed_nc1hwc0_case1_tb | conv+requant+relu 流水 | python 生成器产随机张量 txt（数据已在库） | 生成器 quan_sat_relu_output*.txt | ⚠️ 查路径 |
| sys_tb/…case2_tb | bias2_add 残差融合 | 同上 | 同上 | ⚠️ 查路径 |
| sys_tb/ai_acce_{maxpool,avgpool,dwc}_*_case1_tb | 池化/DWC 通路 | 各自生成器 | 同上 | ⚠️ 查路径 |

### 阶段 Y2.3 — 模型级（ai_acce_core + 真实网络逐模型，9 个 TB 复活）

| TB | 覆盖（CSV 层名） | 输入（需重生成） | 期望 |
|---|---|---|---|
| model0_conv_channel_expan | model.0 6×6/2 + 通道扩展 | input_tensor/kernel/bias int8 txt | quan_sat_relu_output int8 txt |
| model1_conv | model.1 3×3/2 下采样 | 同上 | 同上 |
| model2_m0_cv2_conv_add | C3 瓶颈+残差 Add | + bias2 | quan_sat_relu_output_add |
| model2_cv3 | C3 出口 1×1（Concat 后） | 同上 | 同上 |
| model9_cv2 | SPPF 出口 1×1（ic=1024） | 同上 | 同上 |
| model9_m_maxpool | SPPF MaxPool×3 | 同上 | 同上 |
| model18_conv | PANet 下采样 3×3/2 | 同上 | 同上 |
| model24_m_0/1/2 | 检测头 1×1（oc=33 补零 64） | 同上 | 同上 |

数据源：`rtl_tb/yolov5_tb/python_gen/generate_conv_data_model*.py`（已迁移，随机激励版）按各 TB 的分块参数运行，产物放 `rtl_tb/yolov5_tb/data/model*/`。

### 阶段 Y2.4 — 真网络系统级（ai_acce_top）

| TB | 输入 | 期望 |
|---|---|---|
| （S3.2 重建后新建/复用 case1 壳）000021 整网 | psoc/bin_file/img/000021_*_int8.bin + weight/bias bins + CSV 寄存器流 | ref/layer_output_nc1hwc0_4.bin + 逐层 golden（S3.2 产物） |

## 三、TB 可用性判定

| TB 族 | 判定 | 依据 | 动作 |
|---|---|---|---|
| 9× model TB | **逻辑可用，三处硬伤** | ①宏 `SRC_PATH` 硬编码旧机器 `D:\code\test\...` ②依赖未迁移的 4.2GB golden 数据 ③无内建 PASS/FAIL（只落盘 omap_ddr_int8.txt 供离线比对） | **改造**（重写不现实，每个 95KB 当年跑通）：路径参数化→重生成数据→配离线比对脚本 |
| 2× quan TB | **基本可用** | 数据在库，仅路径硬编码 | 改 1 行路径 |
| 6× sys TB | 待查（大概率同款路径问题） | 数据+生成器都在库 | 查路径→改造 |
| 旧项目单元 TB（alu 7 / dma 5 / mem 2 / pool 4 / control 1） | **未迁移** | 旧项目 tb/ 下，pool 族对应旧架构（FFTAI 已演进 convpool 融合，需甄别） | 迁移 alu/dma/mem；pool 旧 TB 仅作参考，融合池化走 Y2.2 sys TB 覆盖 |
| FFT 轨 unit_tb 模式 | **模板资产** | gen_*.py + run_regression.py + sim/unit_* 独立目录，Test#1~#7 已验证 | 新建单元 TB 一律按此模式 |

## 四、执行顺序（首胜最快原则）

1. **Y2.1 quan 冒烟**（今天）：改路径 → 2022.2 xsim 跑通 → 期望 bit-exact
2. Y2.2 sys_tb case1 复活：路径 → 生成器复跑 → core 级首个整核 PASS
3. Y2.3 model1（最小 3×3/2 层）打通"生成器→TB→比对"全链，再批量 9 个
4. Y2.4 单元 TB 迁移（alu→dma→mem）
5. Y2.5 系统级（依赖 S3.2 golden 重建，与其并行推进）
