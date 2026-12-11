# yolo-diagram 使用与安装说明

> 用途：把 Ultralytics 风格的 YOLO 网络渲染成**论文级模块结构图**（SVG）。
> 解决的问题：ONNX 导出会把 C3k2/SPPF/C2PSA 等模块展开成 Conv/Add/Concat 等基础算子，
> Netron 里看是一大片算子海洋；yolo-diagram 直接从 **YOLO YAML** 出图，
> 以 **Backbone / FPN / PAN / Head** 模块形式展示，通道数、stride、重复次数一目了然。
>
> - 上游仓库：<https://github.com/WangQvQ/yolo-diagram>（MIT，纯 Python，仅依赖 PyYAML）
> - 前代项目：[YAML2ModelGraph](https://github.com/WangQvQ/YAML2ModelGraph)（本仓库另有使用记录）
> - 本仓库实测环境：Windows + Git Bash + Python 3.11

---

## 1. 本仓库已产出的图

| 文件 | 内容 | 生成方式 |
|---|---|---|
| `software/yolov5_software/yolo26/weights/yolo26n_seaships_net_yolodiagram.svg` | YOLO26n 整网：四栏 Backbone/FPN/PAN/Head，stride(/2~/32)、n、Detect P3/P4/P5 | `network` 模式 |
| `software/yolov5_software/yolo26/weights/c3k2_internal_yolodiagram.svg` | C3k2 内部展开：chunk 二分 + 直连支路 + 串行瓶颈链（残差 Add）+ Concat | `module --spec` 模式 |
| `software/yolov5_software/yolo26/weights/yolo26n_seaships_arch.yaml` | 从 checkpoint 导出的架构配置（画整网的输入） | torch 导出，见 §3.1 |

---

## 2. 安装（Windows 实测步骤）

### 2.1 获取源码

**方式一：git clone（官方推荐）**

```bash
git clone --depth 1 https://github.com/WangQvQ/yolo-diagram.git
```

> ⚠️ 实测提醒：git 协议到 GitHub 可能长时间卡死（本次 5 分钟只拉到 1.9M）。
> 卡死就换方式二，9 秒能拉完 3.8MB。

**方式二：tarball 快照（网络差时推荐）**

```bash
curl -L --connect-timeout 20 -o yolo-diagram-main.tar.gz \
  "https://codeload.github.com/WangQvQ/yolo-diagram/tar.gz/refs/heads/main"
mkdir yolo_tarball && tar -xzf yolo-diagram-main.tar.gz -C yolo_tarball
```

> ⚠️ Git Bash 下 tar 的路径要写 POSIX 形式（`/d/...`），写 `D:\...` 会被当成远程主机：
> `tar (child): Cannot connect to D: resolve failed`。

### 2.2 安装到 Python 环境

```bash
pip install <yolo-diagram 源码目录>        # 例: pip install ./yolo_tarball/yolo-diagram-main
```

无管理员权限时 pip 会自动落到**用户 site**
（`C:\Users\<你>\AppData\Roaming\Python\Python311\site-packages`），功能不受影响。

### 2.3 验证安装

```bash
python -m yolo_research_diagram --help
```

> **两个关键坑（本机实测）：**
> 1. 包名 ≠ 导入名：pip 包叫 `yolo-diagram`，导入名是 **`yolo_research_diagram`**。
>    所以 `import yolo_diagram` 必然失败，这不是装错了。
> 2. 用户 site 的 Scripts 目录通常不在 PATH，`yolo-diagram` 命令可能找不到；
>    统一用 `python -m yolo_research_diagram ...` 调用最稳。

---

## 3. 使用

### 3.1 network 模式 — 整网架构图

输入是 Ultralytics 风格的 YAML（`backbone:` / `head:` 列表）。本仓库模型是
`yolo26n_relu_free_silu` 微调的 checkpoint，架构 yaml 在仓库里没有单独文件，
从 checkpoint 里导出一份即可：

```python
import torch, yaml
ckpt = torch.load('weights/best26n_seaships.pt', map_location='cpu', weights_only=False)
y = ckpt['model'].yaml
clean = {k: y[k] for k in ('nc', 'end2end', 'reg_max', 'scales', 'backbone', 'head') if k in y}
yaml.safe_dump(clean, open('weights/yolo26n_seaships_arch.yaml', 'w', encoding='utf-8'),
               sort_keys=False, allow_unicode=True)
```

渲染：

```bash
python -m yolo_research_diagram network weights/yolo26n_seaships_arch.yaml \
    --output weights/yolo26n_seaships_net_yolodiagram.svg \
    --title "YOLO26n SeaShips" \
    --theme yolo13-paper
```

| 参数 | 说明 |
|---|---|
| `--output` | 输出 SVG 路径（必填） |
| `--title` | 图题，可自定义 |
| `--theme` | `yolo13-paper` / `paper-soft` / `paper-mono` |

输出特性：Backbone/FPN/PAN/Head 四栏排版、Top-down/Bottom-up 阶段标注、
每层显示模块类型 + 通道变化 + stride（/8、/16…）+ 重复次数（×2），
三尺度 Detect 头（P3/8 · P4/16 · P5/32）底部对齐。

> 注意：图中通道数是 YAML **标称值**（如 64）。YOLO26n 的 width multiple = 0.25，
> 实际通道 = 标称 × 0.25（如 16）。结构关系不受影响。

### 3.2 module 模式（方式一）--source — 从 nn.Module 源码 AST 解析

```bash
python -m yolo_research_diagram module \
    --source <模块所在 .py> --class-name <类名> --output out.svg
```

静态 AST 分析，不 import、不执行源码文件；能识别嵌套调用、残差相加、
`torch.cat`、`split`/`chunk`。

> ⚠️ 限制：类必须有**本类定义的** `forward()`。
> Ultralytics 的 `C3k2` 继承 `C2f` 的 forward，会报
> `error: Class C3k2 has no forward() method` —— 这种情况用方式二。

### 3.3 module 模式（方式二）--spec — 手工规格描述

对 forward 在父类、或语义无法从源码恢复的模块，写一份 spec YAML
（完整示例见 `software/yolov5_software/yolo26/weights/c3k2_spec.yaml`）：

```yaml
title: "C3k2 (YOLO26n, e=0.25/0.5)"
nodes:
  - {id: x,     label: "Input c1",        kind: input}
  - {id: cv1,   label: "Conv 1×1 → 2·c2", kind: conv}
  - {id: chunk, label: "chunk(2) Split",  kind: split}
  - {id: y0,    label: "y0 直连支路",      kind: feature}
  - {id: y1,    label: "y1 (c2 ch)",      kind: feature}
  - {id: m0,    label: "m0 Bottleneck 残差Add", kind: module}
  - {id: m1,    label: "m1 Bottleneck/C3k 残差Add", kind: module}
  - {id: cat,   label: "Concat [y0,y1,y2,y3]",  kind: merge}
  - {id: cv2,   label: "Conv 1×1 → c2",   kind: conv}
  - {id: out,   label: "Output c2",       kind: output}
edges:
  - {from: x,     to: cv1}
  - {from: cv1,   to: chunk}
  - {from: chunk, to: y0}
  - {from: chunk, to: y1}
  - {from: y1,    to: m0}
  - {from: m0,    to: m1}
  - {from: y0,    to: cat}
  - {from: y1,    to: cat}
  - {from: m0,    to: cat}
  - {from: m1,    to: cat}
  - {from: cat,   to: cv2}
  - {from: cv2,   to: out}
groups:
  - {id: chain, label: "串行瓶颈链 (残差Add 合并点所在)", members: [m0, m1]}
```

```bash
python -m yolo_research_diagram module --spec weights/c3k2_spec.yaml \
    --output weights/c3k2_internal_yolodiagram.svg --theme yolo13-paper
```

---

## 4. 常见问题速查

| 症状 | 原因 | 处理 |
|---|---|---|
| `git clone` 长时间无进度 | git 协议通道不通 | 用 §2.1 方式二 tarball |
| `tar: Cannot connect to D: resolve failed` | Git Bash 把 `D:\` 当远程主机 | 路径改 POSIX：`/d/...` |
| `import yolo_diagram` 失败 | 导入名是 `yolo_research_diagram` | 用 `python -m yolo_research_diagram` |
| `yolo-diagram: command not found` | 用户 site Scripts 不在 PATH | 用 `python -m yolo_research_diagram` |
| `Class C3k2 has no forward() method` | forward 继承自父类 | 改用 `--spec` 规格模式 |
| 图里通道数和实际不符 | YAML 标称值未乘 width multiple | 结构关系正确；数值 ×0.25 换算 |

---

## 5. 本仓库相关工具一览

| 工具 | 用途 | 位置 |
|---|---|---|
| yolo-diagram | 论文级模块结构 SVG（整网 + 模块内部） | pip 用户 site，`python -m yolo_research_diagram` |
| YAML2ModelGraph | YAML → 快速主题 SVG（9 主题，零依赖） | <https://github.com/WangQvQ/YAML2ModelGraph>，本地克隆于 `_tmp_vis_tools/` |
| show_model_struct.py | 逐层文本视图：pt 层表 + ONNX 算子按模块重组 | `software/yolov5_software/yolo26/show_model_struct.py` |

三者配合：**yolo-diagram 看结构（论文插图）、YAML2ModelGraph 快速换主题出图、
show_model_struct.py 对齐 ONNX 算子级细节（QAT 簇分析时用）**。
