# EPUB 排版与微信读书适配指南

本参考文档总结了制作高质感中文 EPUB（尤其是导入微信读书、Apple Books、Kindle）时的核心设计原则与常见坑点，在定制复杂 PDF 转换脚本或微调样式时查阅。

## 1. 微信读书（WeChat Reading）渲染机制与避坑

| 常见问题 | 原因 | 正确做法 |
| :--- | :--- | :--- |
| 夜间模式文字看不清或出现刺眼白块 | CSS 在 `body` 或卡片上写死了 `color: #333` 或 `background: #fff` | 不设置 `body` 背景色与前景色；引用块/卡片底纹用半透明色如 `rgba(180, 160, 120, 0.13)`，文字弱化用 `opacity: 0.78` |
| 无法切换宋体/黑体/楷体 | 在 `body` 上硬编码了 `font-family` 或嵌入了残缺字体 | 正文不指定 `font-family`，仅 `code`/`pre` 使用等宽字体 |
| 书架不显示封面 | 只写了 EPUB3 `properties="cover-image"` 或缺少 `cover.xhtml` | 同时提供 `Images/cover.jpg`（3:4 比例 1200×1600）、`cover.xhtml`、EPUB2 `<meta name="cover">` 和 EPUB3 `properties="cover-image"` |
| 目录为空或扁平无层级 | 只生成了 `nav.xhtml` 或只生成了 `toc.ncx` | 必须**同时生成** EPUB3 `nav.xhtml` 与 EPUB2 `toc.ncx`，并在 `content.opf` 的 `<spine toc="ncx">` 关联 |
| 某一章完全空白或报错 | XHTML 中出现了 HTML 实体如 `&nbsp;`、`&mdash;` 或未自闭合的 `<br>`/`<img>` | 全部使用数字实体（`&#160;`）或直接 UTF-8 字符，所有空标签自闭合，打包后用 `lxml.etree.fromstring()` 严格校验 |
| 字号缩放失效 | 使用了固定 `px` 字号 | 全文统一使用相对单位 `em`，行高使用无单位倍数 `1.75`–`1.8` |

## 2. 两种中文排版节奏（`--style`）

- **`modern`（现代非虚构 / 方法论 / 手册 / 专栏 / PPT 转书）**：
  - `text-indent: 0; margin: 0 0 0.9em 0; line-height: 1.78;`
  - 适合短段落、金句多、带引用块和小标题的现代实用书，阅读节奏呼吸感强。
- **`novel`（小说 / 文学 / 散文 / 长篇连载 TXT）**：
  - `text-indent: 2em; margin: 0 0 0.42em 0; line-height: 1.78;`
  - 标题、引用块、图注、列表项必须覆盖 `text-indent: 0`。

## 3. Chrome/Skia 打印 PDF（Type 3 字体）高精度还原技巧

许多网页导出的 PDF（如电子书稿、飞书/Notion/博客打印版）会用大量 `Unnamed-T3` Type 3 字体子集，导致普通 PDF 提取工具丢失加粗和斜体：

1. **加粗还原**：遍历每个字体的 `xref`，读取其 `/FontDescriptor` 对象中的 `/FontWeight`（`>= 600` 即为粗体）。
2. **斜体还原**：解析页面内容流（`page.read_contents()`）中 `BT ... ET` 块内的 `Tm` 文本变换矩阵（`a b c d e f Tm`），当倾斜分量 `abs(c) > 0.01` 时即为斜体。
3. **字符对齐**：解析每个字体的 `/ToUnicode` CMap 将 `<hex> Tj`/`TJ` 解码为非空字符流，与 `page.get_text("rawdict")` 的非空字符逐一对齐，可达到 100% 逐字精确还原加粗与斜体。
4. **视觉元素还原**：通过 `page.get_drawings()` 识别浅色背景矩形（引用块）、左侧彩色竖条（引用块左边框 / H2 装饰条）、小方点（无序列表项）和细横线（`<hr/>` 分割线），并自动合并跨页被截断的段落和引用块。
