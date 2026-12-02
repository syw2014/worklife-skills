---
name: epub-maker
slug: epub-maker
displayName: EPUB 电子书精排制作（PDF/Word/PPT/TXT/图片转EPUB · 微信读书适配）
version: 1.1.0
tags:
  - epub
  - 电子书
  - 微信读书
  - PDF转EPUB
  - 文档转换
  - OCR
  - 排版
description: >-
  全格式 EPUB 电子书精排制作工具：将 PDF（文字版/网页打印版/扫描版 OCR）、TXT、Markdown、Word (.docx)、PPT (.pptx)、图片/漫画/拍书截图一键重排为符合中文阅读习惯的高品质 EPUB3 电子书。专项适配微信读书（WeChat Reading）、Kindle、Apple Books 与墨水屏阅读器，彻底解决 PDF 导入微信读书格式错乱、字体乱码、跨页断行、目录缺失与夜间深色模式反白失效问题。支持云端视觉优先（WorkBuddy/千问办公免装本地 OCR）、大部头扫描书自动图文分离保图、3:4 书架封面、双层级目录与严格 XML 校验。
  Convert PDF, TXT, Markdown, Word (.docx), PowerPoint (.pptx), and Images (gallery/OCR) into clean, reflowable EPUB3 ebooks optimized for WeChat Reading, Kindle, and Apple Books (Light/Sepia/Dark mode friendly, Windows/macOS/Linux ready).
  触发词：做成 epub、转 epub、PDF转EPUB、Word转EPUB、PPT转EPUB、TXT转EPUB、Markdown转EPUB、图片转EPUB、制作电子书、微信读书导入格式错乱、电子书排版重排。
---

# EPUB Maker — 全格式电子书精排制作（微信读书 / Kindle / Apple Books 专项适配）

将各类文档重构为**流式排版、目录清晰、日间/护眼/夜间深色模式自适应**的高品质 EPUB3（兼容 EPUB2 `toc.ncx`）电子书，全平台兼容 **Windows（WorkBuddy / 千问办公）/ macOS / Linux**。

## 跨平台环境探测（Windows 优先注意）

1. **Python 命令探测**：Windows 上通常为 `python` 或 `py -3`，macOS/Linux 通常为 `python3`。执行脚本前先探测可用命令，不要硬写死 `python3`。
2. **按需轻量安装依赖（国内加速）**：不要盲目全量安装 OCR 大包。仅安装本次格式所需的轻量包，并优先使用国内清华镜像源：
   ```bash
   # 核心必装（所有格式共用，约 10MB）
   python -m pip install Pillow lxml -i https://pypi.tuna.tsinghua.edu.cn/simple
   # 按输入格式按需补装：
   # Markdown: Markdown | PDF: PyMuPDF | Word: python-docx | PPT: python-pptx
   ```

## OCR 与扫描件三级智能路由（云端优先，大部头本地兜底）

遇到**拍书截图、图片转文字、扫描版 PDF**时，按以下优先级选择识别方式，避免 Windows 用户下载重型本地 OCR 包：

1. **第 1 级（默认优先）：宿主自带云端视觉 / 文档解析能力**
   - 适用于：**图片 / 拍书截图（≤ 20 张）**、**短扫描 PDF（≤ 20 页）**，以及**长书的封面、目录页与版面诊断**。
   - 做法：直接使用当前宿主 Agent（如 WorkBuddy、千问办公、Antigravity、Claude Code）自带的多模态视觉或云端文档解析工具识别文字、标题层级与引用块，整理为干净的 Markdown（需要保留的配图正常保存本地并在 Markdown 中引用），再用 `scripts/convert_to_epub.py <clean.md> -o <book.epub>` 封装——**全程零本地 OCR 依赖**。
2. **第 2 级（可选云端 API）**：若环境已配置 `EPUB_OCR_API_KEY` / `DASHSCOPE_API_KEY`（通义千问 VL）或 `OPENAI_API_KEY`，可直接传 `--ocr-engine cloud-api` 走云端视觉接口批量识别。
3. **第 3 级（大部头本地离线兜底）**：适用于 **> 20 页的中长篇/数百页扫描 PDF**（避免消耗过多云端 Token）或隐私离线文档：
   - **macOS**：`--ocr-engine auto` 自动调用原生 **Apple Vision 神经引擎**（免装包、高速高准）。
   - **Windows / Linux**：按需安装 `rapidocr-onnxruntime`（如需自动裁剪扫描页插图，同时安装 `opencv-python-headless`），均提供官方预编译轮子，离线即用。

## 核心工作流

### 1. 诊断源文件（Inspect First）
- **PDF**：用 `fitz`（PyMuPDF）检查页数、嵌入目录（`doc.get_toc()`）、字体类型（是否含 Chrome `Unnamed-T3` Type 3 字体）、文字密度（文字版 vs 扫描版）与插图/水印情况。
  - **常规文字 PDF / 扫描 PDF**：直接运行 `scripts/convert_to_epub.py`（扫描版默认开启插图保留，也可加 `--no-scan-figures` 关闭）。
  - **含复杂排版或 Type 3 字体的精品书稿 PDF**：先读 `references/reading-typography.md` 恢复逐字加粗/斜体与引用块，再调用 `scripts/epub_builder.py` 定制封装。
- **TXT**：小说/文学用 `--style novel`（2em 首行缩进），非虚构/手册/笔记用 `--style modern`（现代段间距）。
- **Word (`.docx`) / Markdown (`.md` 或目录)**：保留标题层级、列表、表格、引用块与本地配图。
- **PPT (`.pptx`)**：转为流式阅读版（含演讲者备注卡片）。
- **图片（单图 / 多图 / 文件夹）**：图集/漫画用 `--image-mode gallery`，拍书/截图转文字书优先走第 1 级宿主云端视觉或 `--image-mode ocr`。

### 2. 执行转换 CLI

```bash
# Windows 用 python / py -3，macOS/Linux 用 python3（路径相对于本技能目录）
python scripts/convert_to_epub.py \
  <输入文件或目录...> \
  -o <输出路径.epub> \
  --title "书名" \
  --author "作者" \
  --style modern \          # modern（非虚构/手册）或 novel（小说 2em 缩进）
  --pdf-mode auto \         # auto | text | ocr | image
  --image-mode gallery \    # gallery（图集/漫画）或 ocr（文字识别）
  --ocr-engine auto         # auto | cloud-api | vision | rapidocr
```

### 3. 良好阅读习惯检查 & 严格校验
1. **主题与字体自适应**：不硬编码白底黑字与正文字体；扫描黑白线稿图自动套用 `figure.scan-fig` 深色模式安全白底圆角框。
2. **双目录 + 标准封面**：同时内置 EPUB3 `nav.xhtml` 与 EPUB2 `toc.ncx`，封面为 3:4（`1200×1600`）标准比例。
3. **严格 XML 校验与抽样检查**：`convert_to_epub.py` 自动运行 `validate_epub()` 校验 `mimetype`、全部 XML/XHTML/OPF/NCX 合法性与零断链，交付前再抽查 1–2 个章节和封面观感。
