# epub-maker — 全格式 EPUB3 电子书精排制作工具

将 **PDF（文字版 / Chrome Type 3 网页打印版 / 扫描版 OCR）、TXT、Markdown、Word (`.docx`)、PPT (`.pptx`)、图片/漫画/拍书截图** 一键重排为符合中文阅读习惯的高品质 **EPUB3（兼容 EPUB2 `toc.ncx`）** 电子书，专项适配**微信读书、Apple Books、Kindle 与墨水屏阅读器**。

- **SkillHub 详情页**：https://skillhub.cn/skills/user_18966f99/epub-maker
- **Agent 指令文件**：[SKILL.md](./SKILL.md)
- **排版规范文档**：[references/reading-typography.md](./references/reading-typography.md)

---

## 代码结构说明

```text
epub-maker/
├── SKILL.md                           # AI Agent 触发词、元数据与标准执行工作流
├── README.md                          # 面向开发者的代码与命令行使用说明（本文件）
├── requirements.txt                   # Python 依赖清单
├── references/
│   └── reading-typography.md          # 微信读书深色/护眼适配原则 & Type 3 PDF 还原指南
└── scripts/
    ├── epub_builder.py                # 核心 EPUB3/EPUB2 打包引擎、样式表、自动封面与 XML 校验器
    └── convert_to_epub.py             # 多格式统一解析与转换 CLI 入口
```

### 核心模块职责

1. **`scripts/epub_builder.py`（核心封装层，可单独 import 复用）**
   - `BookMeta` / `Chapter` / `BookImage`：标准化电子书数据模型，支持两级嵌套目录（`parent_id`）。
   - `get_stylesheet(style)`：内置两套微信读书友好的自适应 CSS（`modern` 现代非虚构段间距 / `novel` 传统 2em 首行缩进），**不硬编码白底黑字与正文字体**，原生兼容日间 / 护眼 / 夜间深色模式。
   - `generate_typographic_cover()` / `normalize_cover_image()`：自动识别 macOS / Windows / Linux 系统中文字体生成 3:4（`1200×1600`）极简封面，或裁剪标准化已有封面图。
   - `optimize_content_image()`：对内嵌图与图集图片自适应缩放与压缩（保留 PNG 透明通道），防止阅读器卡顿。
   - `build_epub_file()`：按标准顺序写入未压缩 `mimetype`、`META-INF/container.xml`、`content.opf`、EPUB3 `nav.xhtml`、EPUB2 `toc.ncx`、`cover.xhtml` 与全部章节 XHTML。
   - `validate_epub()`：使用 `lxml.etree` 对包内全部 XML/XHTML/OPF/NCX 做严格解析校验，并检查全部内链与图片路径是否存在。

2. **`scripts/convert_to_epub.py`（多格式解析与 CLI 层）**
   - `convert_pdf()`：自动检测文字密度（区分文字版与扫描版），支持 PDF 书签目录或字号启发式分章、重复页眉页脚与页码过滤、内嵌图抽取、跨行断句合并，以及扫描版 `rapidocr_onnxruntime` 本地 OCR 重排。
   - `convert_txt()`：自动探测编码（UTF-8 / GB18030 / GBK / Big5），按中英文章节正则智能分章。
   - `convert_markdown()`：支持单 `.md` 按 `#` 分章或整目录多文件合集，保留表格、代码块、引用块与本地配图。
   - `convert_docx()`：基于 `python-docx` 按文档原始顺序遍历段落、标题（H1/H2/H3）、列表、表格与内嵌图片。
   - `convert_pptx()`：基于 `python-pptx` 将幻灯片转为流式阅读章节，并将演讲者备注渲染为橄榄绿注释块。
   - `convert_images()`：支持图集/漫画模式（`--image-mode gallery`，自然排序）与拍书/截图文字识别模式（`--image-mode ocr`）。

---

## 环境安装与命令行用法

> **Windows（WorkBuddy / 千问办公）提示**：优先按需安装轻量核心包（约 10MB），无需提前安装重型 OCR 包；拍书截图或短扫描 PDF 优先使用宿主自带的云端视觉能力。

```bash
# 1. 安装核心依赖（国内推荐清华镜像源）
python -m pip install Pillow lxml Markdown PyMuPDF python-docx python-pptx -i https://pypi.tuna.tsinghua.edu.cn/simple

# （可选）仅在 Windows/Linux 处理上百页超大扫描 PDF 且不使用云端 API 时安装：
# python -m pip install rapidocr-onnxruntime opencv-python-headless -i https://pypi.tuna.tsinghua.edu.cn/simple

# 2. PDF 转 EPUB（自动识别文字版 / 扫描版；支持云端 API / macOS Vision / RapidOCR）
python scripts/convert_to_epub.py book.pdf -o book.epub --title "书名" --author "作者"

# 使用通义千问 VL 等云端视觉 API 识别扫描 PDF（免装本地 OCR）
# export DASHSCOPE_API_KEY=sk-xxx
# python scripts/convert_to_epub.py scanned.pdf -o book.epub --pdf-mode ocr --ocr-engine cloud-api

# 3. TXT 小说转 EPUB（首行缩进 2em）
python scripts/convert_to_epub.py novel.txt -o novel.epub --author "作者" --style novel

# 4. Word / Markdown / PPT 转 EPUB
python scripts/convert_to_epub.py report.docx -o report.epub
python scripts/convert_to_epub.py slides.pptx -o slides.epub --title "分享文稿"
python scripts/convert_to_epub.py ./docs_folder -o handbook.epub --title "工作手册"

# 5. 图片文件夹转图集/漫画 EPUB 或 OCR 文字书
python scripts/convert_to_epub.py ./manga_pages -o manga.epub --image-mode gallery
python scripts/convert_to_epub.py ./book_photos -o book.epub --image-mode ocr
```

### 常用参数一览

| 参数 | 说明 | 默认值 |
| :--- | :--- | :--- |
| `-o, --output` | 输出 `.epub` 文件路径（必填） | — |
| `--title` | 书名（不填则默认取输入文件名） | 输入文件名 |
| `--author` | 作者名 | `未知作者` |
| `--cover` | 自定义封面图片路径（自动裁剪为 1200×1600） | PDF 首页 / 自动排版封面 |
| `--style` | 排版风格：`modern`（非虚构段间距）或 `novel`（2em 首行缩进） | `modern` |
| `--pdf-mode` | PDF 模式：`auto` / `text` / `ocr` / `image` | `auto` |
| `--image-mode` | 图片模式：`gallery`（图集/漫画）或 `ocr`（文字识别重排） | `gallery` |
