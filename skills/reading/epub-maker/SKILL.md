---
name: epub-maker
slug: epub-maker
displayName: EPUB 电子书精排制作（PDF/Word/PPT/TXT/图片转EPUB · 微信读书适配）
version: 1.0.1
tags:
  - epub
  - 电子书
  - 微信读书
  - PDF转EPUB
  - 文档转换
  - OCR
  - 排版
description: >-
  全格式 EPUB 电子书精排制作工具：将 PDF（文字版/网页打印版/扫描版 OCR）、TXT、Markdown、Word (.docx)、PPT (.pptx)、图片/漫画/拍书截图一键重排为符合中文阅读习惯的高品质 EPUB3 电子书。专项适配微信读书（WeChat Reading）、Kindle、Apple Books 与墨水屏阅读器，彻底解决 PDF 导入微信读书格式错乱、字体乱码、跨页断行、目录缺失与夜间深色模式反白失效问题。支持自动生成 3:4 书架封面、双层级目录与严格 XML 校验。
  Convert PDF, TXT, Markdown, Word (.docx), PowerPoint (.pptx), and Images (gallery/OCR) into clean, reflowable EPUB3 ebooks optimized for WeChat Reading, Kindle, and Apple Books (Light/Sepia/Dark mode friendly).
  触发词：做成 epub、转 epub、PDF转EPUB、Word转EPUB、PPT转EPUB、TXT转EPUB、Markdown转EPUB、图片转EPUB、制作电子书、微信读书导入格式错乱、电子书排版重排。
---

# EPUB Maker — 全格式电子书精排制作（微信读书 / Kindle / Apple Books 专项适配）

将各类文档重构为**流式排版、目录清晰、日间/护眼/夜间深色模式自适应**的高品质 EPUB3（兼容 EPUB2 `toc.ncx`）电子书，专治 PDF 导入微信读书时的字体错乱、跨页断行、图片溢出、目录缺失与深色模式失效。

## 支持格式与核心能力

| 输入格式 | 处理能力 |
| :--- | :--- |
| **PDF (`.pdf`)** | 文字版自动识别目录/字号分章、抽取内嵌图、去页眉页脚与裸页码、合并跨行/跨页断句；扫描版自动检测并走本地 `rapidocr_onnxruntime` OCR 重排（也支持 `--pdf-mode image` 保留原图）；支持 Chrome Type 3 字体 PDF 逐字还原加粗/斜体与引用块 |
| **TXT (`.txt`)** | 自动识别 UTF-8 / GB18030 / GBK / Big5 编码，智能中英文章节切分，支持小说传统首行缩进（`novel`）与现代非虚构段间距（`modern`） |
| **Markdown (`.md` / 文件夹)** | 支持单文件按 `#` 分章或整目录多文件合集，保留表格、代码块、引用块与本地配图 |
| **Word (`.docx`)** | 保留 H1/H2/H3 标题层级、加粗/斜体、列表、表格、引用块与全部内嵌图片 |
| **PowerPoint (`.pptx`)** | 转为流式阅读版：每页幻灯片转为结构化章节（标题、正文、表格、配图），并将演讲者备注渲染为橄榄绿注释卡片 |
| **图片 / 漫画 / 拍书截图** | 支持 `--image-mode gallery`（自然排序、自适应瘦身图集/漫画）与 `--image-mode ocr`（本地中文 OCR 识别重排为流式文字书） |

## 核心工作流

收到转换请求后，按以下 4 步执行：

### 1. 诊断源文件（Inspect First）
在直接转换前，先快速探查输入文件的类型与特征：
- **PDF**：用 `fitz`（PyMuPDF）检查页数、是否存在嵌入目录（`doc.get_toc()`）、字体类型（是否包含 Chrome/Skia 打印产生的 `Unnamed-T3` Type 3 字体）、文字密度（区分文字版与扫描版）、以及是否有引用块/双栏/卡片/页眉页脚。
  - **常规文字 PDF / 扫描 PDF**：直接运行 `scripts/convert_to_epub.py`。
  - **含复杂排版或 Type 3 字体的精品书稿 PDF**：先读取 `references/reading-typography.md` 中的 Type 3 字体解析策略（解析 `FontDescriptor` 字重与 `Tm` 倾斜矩阵恢复 100% 精确加粗/斜体，结合 `get_drawings()` 识别引用块与列表），再调用 `scripts/epub_builder.py` 的 `build_epub_file()` 与 `validate_epub()` 组装定制精品 EPUB。
- **TXT**：小说/文学用 `--style novel`（2em 首行缩进），非虚构/手册/笔记用 `--style modern`（现代段间距）。
- **Word (`.docx`) / Markdown (`.md`)**：确认标题层级（H1 分章、H2 小节）与本地图片路径。
- **PPT (`.pptx`)**：默认流式阅读版（含演讲备注）。
- **图片（单图 / 多图 / 文件夹）**：图集/漫画用 `--image-mode gallery`，拍书/截图转文字书用 `--image-mode ocr`。

### 2. 执行转换（CLI 或 `epub_builder` 引擎）

脚本位于本技能目录的 `scripts/` 下（若环境缺少依赖，先运行 `pip install -r requirements.txt`）：

```bash
# 通用多格式转换 CLI（路径相对于本技能目录）
python3 scripts/convert_to_epub.py \
  <输入文件或目录...> \
  -o <输出路径.epub> \
  --title "书名" \
  --author "作者" \
  --style modern \          # modern（非虚构/手册）或 novel（小说首行缩进）
  --pdf-mode auto \         # auto | text | ocr | image
  --image-mode gallery      # gallery（图集/漫画）或 ocr（文字识别）
```

可选参数：
- `--cover <path>`：指定自定义封面（自动裁剪压缩为标准 3:4 `1200×1600` 高清 JPEG；不指定时 PDF 默认渲染首页，其他格式自动生成极简编辑风排版封面）。
- `--description "..."`：写入 EPUB 书籍简介元数据。

### 3. 良好阅读习惯检查（Reading Quality Checklist）

交付前必须确认满足以下标准（详见 `references/reading-typography.md`）：
1. **主题与字体完全自适应**：不在 `body` 上硬编码白底黑字或正文字体，确保微信读书的日间 / 护眼 / 夜间深色模式与字体切换正常生效。
2. **章节独立切分 + 双目录**：每章独立 `.xhtml` 文件，同时内置 EPUB3 `nav.xhtml` 与 EPUB2 `toc.ncx`（支持两级折叠目录）。
3. **段落与断行清理**：合并跨行/跨页断句，去除重复页眉页脚、裸页码和残留 Markdown 符号。
4. **图片自适应与瘦身**：图片均设置 `max-width: 100%; height: auto;`，大图按需缩放压缩（≤ 1600–1800px）。
5. **封面规范**：同时声明 EPUB2 `<meta name="cover" content="cover-image"/>` 与 EPUB3 `properties="cover-image"`。

### 4. 严格校验与抽样检查（Validate & Spot-Check）

1. **结构与严格 XML 校验**：`convert_to_epub.py` 自动运行 `validate_epub()`，校验 `mimetype` 置顶未压缩、全部 XML/XHTML/OPF/NCX 严格合法（无 `&nbsp;` 等未定义实体）、零失效内链/图链。
2. **内容抽样检查**：抽查前 1–2 个章节与末尾章节的 XHTML，确认标题、加粗/斜体、引用块、图片引用自然无错乱。

## 依赖环境

见 `requirements.txt`：
- `PyMuPDF`（PDF 解析与渲染）
- `python-docx`（Word 解析）
- `python-pptx`（PPT 解析）
- `Markdown`（Markdown 解析）
- `Pillow`（图片优化与自动封面）
- `lxml`（严格 XML 校验）
- `rapidocr-onnxruntime`（扫描 PDF / 图片本地中文 OCR）
