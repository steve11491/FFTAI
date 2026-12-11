# Pandoc md→Word 转换工具使用说明

> 用途：把 Markdown 文档转换为 Word（docx）文件，支持**自动嵌入图片**（流程图、数据图等）。
> 工具：Pandoc 3.6.4（通用标记格式转换器，Haskell 编写，GPL v2+）。
>
> - 上游仓库：<https://github.com/jgm/pandoc>
> - 本机安装位置：`D:\project_PLF\MineU\Pandoc\pandoc-3.6.4\pandoc.exe`
> - 安装方式：官方 Windows zip 包解压（**绿色版**，无需安装器、无需管理员权限）
> - 官方手册：<https://pandoc.org/MANUAL.html>

---

## 1. 一句话用法

```powershell
& "D:\project_PLF\MineU\Pandoc\pandoc-3.6.4\pandoc.exe" 输入.md -o 输出.docx
```

⚠️ **关键前提：必须在 Markdown 文件所在目录下执行**（否则相对路径的图片会丢失，见 §4）。

---

## 2. 安装位置与结构

```
D:\project_PLF\MineU\Pandoc\
├── pandoc-3.6.4\
│   ├── pandoc.exe      ← 主程序（唯一需要的文件）
│   ├── COPYING.rtf / COPYRIGHT.txt
│   └── MANUAL.html     ← 官方手册
└── pandoc-3.6.4-windows-x86_64.zip  ← 安装包备份（可删除）
```

该版本编译特性：`+server +lua`（Lua 5.4），支持 Lua 过滤器。

---

## 3. 三种调用方式（按推荐度排序）

### 方式 A：封装 PowerShell 脚本（推荐，自动处理图片路径）

把下面脚本存为 `md2docx.ps1`（放任意目录），以后在任何位置调用都不会丢图片：

```powershell
param(
    [Parameter(Mandatory=$true)][string]$MarkdownFile,
    [string]$OutputFile,          # 缺省 = 与输入同名 .docx，放在输入文件旁
    [string]$Pandoc = "D:\project_PLF\MineU\Pandoc\pandoc-3.6.4\pandoc.exe"
)

$src = (Resolve-Path $MarkdownFile).Path
if (-not $OutputFile) { $OutputFile = [IO.Path]::ChangeExtension($src, ".docx") }
$dir = Split-Path $src -Parent

# 关键：切换到文档所在目录再转换，保证相对路径图片能正确解析
Push-Location $dir
try {
    & $Pandoc (Split-Path $src -Leaf) -o $OutputFile
    if ($LASTEXITCODE -eq 0) { Write-Host "OK: $OutputFile" }
} finally { Pop-Location }
```

用法（可从任意目录调用）：

```powershell
.\md2docx.ps1 "C:\某个目录\文档.md"                          # 输出到文档旁边
.\md2docx.ps1 "C:\某个目录\文档.md" -OutputFile "D:\out\文档.docx"
```

### 方式 B：绝对路径直接调用（最简单，需手动 cd）

```powershell
cd "C:\目标目录"                        # ← 先进入文档所在目录，图片才能嵌入
& "D:\project_PLF\MineU\Pandoc\pandoc-3.6.4\pandoc.exe" 文档.md -o 文档.docx
```

### 方式 C：加入 PATH（全局可用，一劳永逸）

用户级 PATH 添加 `D:\project_PLF\MineU\Pandoc\pandoc-3.6.4`，之后直接 `pandoc`：

```powershell
[Environment]::SetEnvironmentVariable(
    "Path",
    [Environment]::GetEnvironmentVariable("Path","User") + ";D:\project_PLF\MineU\Pandoc\pandoc-3.6.4",
    "User")
# 重开一个 PowerShell 窗口后生效
cd "C:\目标目录"
pandoc 文档.md -o 文档.docx
```

---

## 4. 重点：图片为什么必须"进目录"再转

Pandoc 解析 md 里的相对图片路径（如 `![](images/xx.png)`）时，
**以当前工作目录为基准，而不是 md 文件所在目录**。

- ✅ 在文档目录下执行 → 图片正常嵌入 docx（`word/media/` 下可见）
- ❌ 在其他目录执行 → 报 `Could not fetch resource images/...`，图片被替换成文字描述

**验证图片是否嵌入**（检查 docx 内部）：

```powershell
Add-Type -AssemblyName System.IO.Compression.FileSystem
$z = [IO.Compression.ZipFile]::OpenRead("输出.docx")
($z.Entries | Where-Object { $_.FullName -like "word/media/*" }).Count
$z.Dispose()
```

---

## 5. 常用命令示例

```powershell
# 基本转换（格式由扩展名自动推断）
pandoc 输入.md -o 输出.docx

# 批量转换目录下全部 .md（排除指定文件）
$dir = "C:\某目录"; $skip = "00-清单.md"
Get-ChildItem "$dir\*.md" | Where-Object Name -ne $skip | ForEach-Object {
    pandoc $_.FullName -o ([IO.Path]::ChangeExtension($_.FullName, ".docx"))
}

# 转 PDF（默认需 LaTeX 引擎，未安装则不可用）
# pandoc 输入.md -o 输出.pdf --pdf-engine=wkhtmltopdf

# 转其他格式：HTML / PPTX / EPUB
pandoc 输入.md -o 输出.html -s
pandoc 输入.md -o 输出.pptx
pandoc 输入.md -o 输出.epub

# 自定义 Word 样式（需要先导出模板再改）
# pandoc -o reference.docx --print-default-data-file reference.docx
# 之后：pandoc 输入.md -o 输出.docx --reference-doc=reference.docx
```

---

## 6. 常见问题速查

| 症状 | 原因 | 处理 |
|---|---|---|
| 报 `Could not fetch resource images/...` | 当前工作目录不是 md 所在目录 | `cd` 到文档目录再转，或用方式 A 脚本 |
| 生成的 docx 很小、图全是文字 | 同上 | 重转，并验证 `word/media` 数量 |
| 中文标题/内容乱码 | 文件不是 UTF-8 | 用 UTF-8 编码保存 md；Pandoc 默认 UTF-8 |
| 表格错位 | Pandoc 不支持复杂合并单元格 | md 表格保持简单行列结构 |
| 转 PDF 报错 | 缺 LaTeX 引擎 | 改 `--pdf-engine` 或跳过 PDF 需求 |
| 目录（TOC） | — | `pandoc 输入.md -o 输出.docx --toc --toc-depth=3` |

---

## 7. 本仓库相关工具一览

| 工具 | 用途 | 位置 |
|---|---|---|
| pandoc | 通用 md→Word/PDF/HTML/PPTX 转换，嵌入图片 | `D:\project_PLF\MineU\Pandoc\pandoc-3.6.4\pandoc.exe` |
| yolo-diagram | 论文级 YOLO 模块结构 SVG | 见 `yolo-diagram使用说明.md` |
