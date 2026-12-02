#!/usr/bin/env python3
"""
Core EPUB3 (+ EPUB2 toc.ncx) packager, cover generator, stylesheet library,
and strict XML/structure validator optimized for WeChat Reading (微信读书),
Apple Books, and Kindle.
"""

from dataclasses import dataclass, field
import html
import io
import os
import re
import uuid
import zipfile
from typing import Dict, List, Optional, Tuple

from lxml import etree
from PIL import Image, ImageDraw, ImageFont


@dataclass
class Chapter:
    id: str
    filename: str
    title: str
    body_html: str
    parent_id: Optional[str] = None
    body_class: str = ""


@dataclass
class BookImage:
    id: str
    filename: str  # relative inside OEBPS/Images/, e.g. "img_001.jpg"
    media_type: str  # "image/jpeg" | "image/png" | "image/webp"
    data: bytes


@dataclass
class BookMeta:
    title: str
    author: str = "未知作者"
    language: str = "zh-CN"
    description: str = ""
    date: str = ""
    style: str = "modern"  # "modern" (non-fiction) or "novel" (2em indent)
    book_id: str = ""


# ---------------------------------------------------------------------------
# Theme-Adaptive Stylesheets (Safe for WeChat Reading Light / Sepia / Dark)
# ---------------------------------------------------------------------------

BASE_CSS = """@charset "UTF-8";

/* Theme-adaptive EPUB stylesheet for WeChat Reading, Apple Books, Kindle.
   Intentionally avoids hardcoded white background, dark body text, and fixed
   font-family so user theme (Light/Sepia/Dark) and font switching work cleanly.
*/

body {
  margin: 0;
  padding: 0 4%;
  font-size: 1em;
  line-height: 1.78;
  text-align: justify;
  word-wrap: break-word;
  -webkit-hyphens: auto;
  hyphens: auto;
}

p.kicker {
  margin: 1.6em 0 0.45em 0;
  font-size: 0.78em;
  font-weight: 600;
  letter-spacing: 0.12em;
  color: #D95333;
  text-align: left;
  text-indent: 0;
}

h1 {
  margin: 0.4em 0 0.9em 0;
  font-size: 1.52em;
  font-weight: 700;
  line-height: 1.38;
  text-align: left;
  page-break-after: avoid;
  break-after: avoid;
}

h2 {
  margin: 1.6em 0 0.7em 0;
  font-size: 1.18em;
  font-weight: 700;
  line-height: 1.45;
  text-align: left;
  page-break-after: avoid;
  break-after: avoid;
}

h2.accent-heading {
  padding-left: 0.65em;
  border-left: 3px solid #D95333;
}

h3 {
  margin: 1.3em 0 0.55em 0;
  font-size: 1.05em;
  font-weight: 700;
  line-height: 1.5;
  text-align: left;
  page-break-after: avoid;
  break-after: avoid;
}

p.chapter-lead {
  margin: 0 0 1.5em 0;
  padding: 0 0 1em 0;
  font-size: 0.94em;
  font-style: italic;
  line-height: 1.72;
  opacity: 0.78;
  border-bottom: 1px solid rgba(140, 130, 115, 0.28);
  text-align: left;
  text-indent: 0;
}

strong { font-weight: 700; }
em { font-style: italic; opacity: 0.86; }
p.thought { opacity: 0.78; }

blockquote {
  margin: 1.1em 0;
  padding: 0.82em 1.05em;
  border-left: 3px solid #D95333;
  border-radius: 0 6px 6px 0;
  background-color: rgba(180, 160, 120, 0.13);
  font-size: 0.95em;
  line-height: 1.72;
}

blockquote.quote-olive {
  border-left-color: #8BA300;
}

blockquote p {
  margin: 0 0 0.5em 0;
  text-indent: 0;
}

blockquote p:last-child { margin-bottom: 0; }

ul, ol {
  margin: 0.7em 0 1em 0;
  padding-left: 1.45em;
}

li {
  margin: 0.35em 0;
  line-height: 1.74;
}

hr.section-divider {
  border: 0;
  border-top: 1px solid rgba(140, 130, 115, 0.3);
  margin: 1.7em 0 1.2em 0;
}

a {
  color: #D95333;
  text-decoration: none;
}

/* Tables */
table {
  width: 100%;
  border-collapse: collapse;
  margin: 1.1em 0;
  font-size: 0.9em;
  line-height: 1.55;
}

th, td {
  border: 1px solid rgba(140, 130, 115, 0.32);
  padding: 0.45em 0.6em;
  text-align: left;
  vertical-align: top;
}

th {
  font-weight: 700;
  background-color: rgba(180, 160, 120, 0.16);
}

/* Code blocks */
pre {
  margin: 1em 0;
  padding: 0.8em 0.95em;
  border-radius: 6px;
  background-color: rgba(140, 140, 140, 0.14);
  font-size: 0.85em;
  line-height: 1.55;
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-all;
}

code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.9em;
}

/* Responsive figures & images */
figure {
  margin: 1.2em 0;
  padding: 0;
  text-align: center;
  page-break-inside: avoid;
  break-inside: avoid;
}

figure img, p img {
  max-width: 100%;
  height: auto;
  display: block;
  margin: 0.5em auto;
  border-radius: 4px;
}

/* Scanned line-art figures stay crisp in Dark Mode */
figure.scan-fig img {
  background-color: #FFFFFF;
  padding: 6px;
  border-radius: 6px;
  box-sizing: border-box;
}

figcaption {
  margin-top: 0.4em;
  font-size: 0.84em;
  opacity: 0.72;
  text-align: center;
}

/* Slide speaker notes */
.speaker-notes {
  margin: 1em 0 1.4em 0;
  padding: 0.75em 1em;
  border-left: 3px solid #8BA300;
  background-color: rgba(139, 163, 0, 0.08);
  font-size: 0.9em;
  line-height: 1.68;
}

.speaker-notes-label {
  font-size: 0.82em;
  font-weight: 700;
  color: #6A7900;
  margin: 0 0 0.3em 0;
  text-indent: 0;
}

/* Cover & full-page gallery */
body.cover-page, body.gallery-page {
  margin: 0;
  padding: 0;
  text-align: center;
}

.cover-wrap, .gallery-wrap {
  margin: 0;
  padding: 0;
  text-align: center;
}

.cover-wrap img, .gallery-wrap img {
  max-width: 100%;
  max-height: 100vh;
  height: auto;
  display: block;
  margin: 0 auto;
}
"""

MODERN_PARA_CSS = """
/* Modern non-fiction / manual paragraph rhythm */
p {
  margin: 0 0 0.9em 0;
  text-indent: 0;
}
"""

NOVEL_PARA_CSS = """
/* Classic Chinese fiction / literature paragraph rhythm */
p {
  margin: 0 0 0.42em 0;
  text-indent: 2em;
}
p.no-indent, p.kicker, p.chapter-lead, blockquote p, li p, td p, th p, figcaption {
  text-indent: 0;
}
"""


def get_stylesheet(style: str = "modern") -> str:
    return BASE_CSS + (NOVEL_PARA_CSS if style == "novel" else MODERN_PARA_CSS)


# ---------------------------------------------------------------------------
# Automatic Typographic Cover Generator (1200x1600, 3:4 standard ratio)
# ---------------------------------------------------------------------------

def _find_cjk_font(bold: bool = False) -> Optional[str]:
    candidates_bold = [
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/Supplemental/Songti.ttc",
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/msyh.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    ]
    candidates_reg = [
        "/System/Library/Fonts/Supplemental/Songti.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "C:/Windows/Fonts/simsun.ttc",
        "C:/Windows/Fonts/msyh.ttc",
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    ]
    for path in (candidates_bold if bold else candidates_reg):
        if os.path.exists(path):
            return path
    return None


def _wrap_text_for_cover(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> List[str]:
    lines = []
    cur = ""
    for ch in text:
        test = cur + ch
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] > max_width and cur:
            lines.append(cur)
            cur = ch
        else:
            cur = test
    if cur:
        lines.append(cur)
    return lines


def generate_typographic_cover(title: str, author: str = "", subtitle: str = "") -> bytes:
    w, h = 1200, 1600
    img = Image.new("RGB", (w, h), (250, 248, 244))
    draw = ImageDraw.Draw(img)

    # Subtle editorial frame & top/bottom accent bar
    draw.rectangle([120, 140, 240, 148], fill=(217, 83, 51))
    draw.rectangle([120, 1440, 1080, 1446], fill=(217, 83, 51))

    font_bold_path = _find_cjk_font(bold=True)
    font_reg_path = _find_cjk_font(bold=False)

    title_size = 96 if len(title) <= 10 else (76 if len(title) <= 18 else 62)
    try:
        title_font = ImageFont.truetype(font_bold_path, title_size) if font_bold_path else ImageFont.load_default()
        sub_font = ImageFont.truetype(font_reg_path, 38) if font_reg_path else ImageFont.load_default()
        author_font = ImageFont.truetype(font_reg_path, 42) if font_reg_path else ImageFont.load_default()
        kicker_font = ImageFont.truetype(font_reg_path, 28) if font_reg_path else ImageFont.load_default()
    except Exception:
        title_font = sub_font = author_font = kicker_font = ImageFont.load_default()

    draw.text((120, 175), "E-BOOK EDITION", fill=(140, 130, 118), font=kicker_font)

    # Title
    y = 430
    for line in _wrap_text_for_cover(draw, title, title_font, w - 240):
        draw.text((120, y), line, fill=(38, 38, 38), font=title_font)
        y += int(title_size * 1.35)

    # Subtitle
    if subtitle:
        y += 30
        for line in _wrap_text_for_cover(draw, subtitle, sub_font, w - 240)[:3]:
            draw.text((120, y), line, fill=(115, 110, 104), font=sub_font)
            y += 56

    # Author
    if author and author != "未知作者":
        y_auth = max(y + 110, 1020)
        draw.ellipse([120, y_auth + 14, 136, y_auth + 30], fill=(139, 163, 0))
        draw.text((156, y_auth), f"{author} 著", fill=(55, 55, 55), font=author_font)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92, optimize=True)
    return buf.getvalue()


def normalize_cover_image(image_bytes: bytes, target_w: int = 1200, target_h: int = 1600) -> bytes:
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    w, h = img.size
    target_ratio = target_w / target_h
    cur_ratio = w / h
    if cur_ratio > target_ratio:
        new_w = int(h * target_ratio)
        left = (w - new_w) // 2
        img = img.crop((left, 0, left + new_w, h))
    else:
        new_h = int(w / target_ratio)
        top = int((h - new_h) * 0.5)
        img = img.crop((0, max(0, top), w, min(h, top + new_h)))
    img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92, optimize=True)
    return buf.getvalue()


def optimize_content_image(image_bytes: bytes, max_dim: int = 1600, quality: int = 86) -> Tuple[bytes, str, str]:
    """Optimize an image for e-readers (resize overly huge photos, preserve PNG transparency if needed)."""
    img = Image.open(io.BytesIO(image_bytes))
    has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    if max(img.size) > max_dim:
        img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    if has_alpha:
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue(), "image/png", ".png"
    if img.mode != "RGB":
        img = img.convert("RGB")
    img.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue(), "image/jpeg", ".jpg"


# ---------------------------------------------------------------------------
# XHTML Wrapper & EPUB3/EPUB2 Packager
# ---------------------------------------------------------------------------

def wrap_xhtml(title: str, body_html: str, body_class: str = "", lang: str = "zh-CN") -> str:
    cls_attr = f' class="{body_class}"' if body_class else ""
    # Replace HTML-only named entities that break strict XML parsers
    safe_body = body_html.replace("&nbsp;", "&#160;")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE html>\n'
        f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="{lang}" lang="{lang}">\n'
        '<head>\n'
        '  <meta charset="UTF-8"/>\n'
        f'  <title>{html.escape(title)}</title>\n'
        '  <link rel="stylesheet" type="text/css" href="../Styles/style.css"/>\n'
        '</head>\n'
        f'<body{cls_attr}>\n'
        f'{safe_body}\n'
        '</body>\n'
        '</html>\n'
    )


def build_epub_file(
    output_path: str,
    meta: BookMeta,
    chapters: List[Chapter],
    images: Optional[List[BookImage]] = None,
    cover_bytes: Optional[bytes] = None,
) -> str:
    images = images or []
    book_uuid = meta.book_id or str(uuid.uuid5(uuid.NAMESPACE_URL, f"epub-maker:{meta.title}:{meta.author}"))

    if cover_bytes is None:
        cover_bytes = generate_typographic_cover(meta.title, meta.author, meta.description[:36] if meta.description else "")
    else:
        cover_bytes = normalize_cover_image(cover_bytes)

    stylesheet = get_stylesheet(meta.style)
    cover_xhtml = wrap_xhtml(
        "封面",
        f'<div class="cover-wrap"><img src="../Images/cover.jpg" alt="{html.escape(meta.title)}"/></div>',
        body_class="cover-page",
        lang=meta.language,
    )

    # Hierarchical TOC tree
    top_items = [c for c in chapters if c.parent_id is None]
    children_map: Dict[str, List[Chapter]] = {}
    for c in chapters:
        if c.parent_id is not None:
            children_map.setdefault(c.parent_id, []).append(c)

    # EPUB3 nav.xhtml
    nav_li_lines = []
    for c in top_items:
        kids = children_map.get(c.id, [])
        if kids:
            kid_lis = "\n".join(
                f'          <li><a href="{k.filename}">{html.escape(k.title)}</a></li>'
                for k in kids
            )
            nav_li_lines.append(
                f'      <li>\n        <a href="{c.filename}">{html.escape(c.title)}</a>\n'
                f'        <ol>\n{kid_lis}\n        </ol>\n      </li>'
            )
        else:
            nav_li_lines.append(f'      <li><a href="{c.filename}">{html.escape(c.title)}</a></li>')

    nav_xhtml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE html>\n'
        f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="{meta.language}" lang="{meta.language}">\n'
        '<head>\n  <meta charset="UTF-8"/>\n  <title>目录</title>\n'
        '  <link rel="stylesheet" type="text/css" href="../Styles/style.css"/>\n</head>\n'
        '<body>\n  <nav epub:type="toc" id="toc">\n    <h1>目录</h1>\n    <ol>\n'
        + "\n".join(nav_li_lines)
        + "\n    </ol>\n  </nav>\n</body>\n</html>\n"
    )

    # EPUB2 toc.ncx
    ncx_points = []
    play_order = 1
    depth = 1
    for c in top_items:
        kids = children_map.get(c.id, [])
        po = play_order
        play_order += 1
        if kids:
            depth = 2
            kid_xml = []
            for k in kids:
                kpo = play_order
                play_order += 1
                kid_xml.append(
                    f'      <navPoint id="nav-{k.id}" playOrder="{kpo}">\n'
                    f'        <navLabel><text>{html.escape(k.title)}</text></navLabel>\n'
                    f'        <content src="Text/{k.filename}"/>\n'
                    f'      </navPoint>'
                )
            ncx_points.append(
                f'    <navPoint id="nav-{c.id}" playOrder="{po}">\n'
                f'      <navLabel><text>{html.escape(c.title)}</text></navLabel>\n'
                f'      <content src="Text/{c.filename}"/>\n'
                + "\n".join(kid_xml)
                + "\n    </navPoint>"
            )
        else:
            ncx_points.append(
                f'    <navPoint id="nav-{c.id}" playOrder="{po}">\n'
                f'      <navLabel><text>{html.escape(c.title)}</text></navLabel>\n'
                f'      <content src="Text/{c.filename}"/>\n'
                f'    </navPoint>'
            )

    toc_ncx = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n'
        '  <head>\n'
        f'    <meta name="dtb:uid" content="urn:uuid:{book_uuid}"/>\n'
        f'    <meta name="dtb:depth" content="{depth}"/>\n'
        '    <meta name="dtb:totalPageCount" content="0"/>\n'
        '    <meta name="dtb:maxPageNumber" content="0"/>\n'
        '  </head>\n'
        f'  <docTitle><text>{html.escape(meta.title)}</text></docTitle>\n'
        f'  <docAuthor><text>{html.escape(meta.author)}</text></docAuthor>\n'
        '  <navMap>\n'
        + "\n".join(ncx_points)
        + '\n  </navMap>\n</ncx>\n'
    )

    # content.opf
    manifest_items = [
        '    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '    <item id="nav" href="Text/nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '    <item id="css" href="Styles/style.css" media-type="text/css"/>',
        '    <item id="cover-image" href="Images/cover.jpg" media-type="image/jpeg" properties="cover-image"/>',
        '    <item id="cover" href="Text/cover.xhtml" media-type="application/xhtml+xml"/>',
    ]
    for img in images:
        manifest_items.append(
            f'    <item id="{img.id}" href="Images/{img.filename}" media-type="{img.media_type}"/>'
        )
    spine_items = ['    <itemref idref="cover" linear="yes"/>']
    for c in chapters:
        manifest_items.append(
            f'    <item id="{c.id}" href="Text/{c.filename}" media-type="application/xhtml+xml"/>'
        )
        spine_items.append(f'    <itemref idref="{c.id}"/>')

    first_text = chapters[0].filename if chapters else "cover.xhtml"
    desc_xml = f"    <dc:description>{html.escape(meta.description)}</dc:description>\n" if meta.description else ""
    date_xml = f"    <dc:date>{html.escape(meta.date)}</dc:date>\n" if meta.date else ""

    content_opf = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="BookId" xml:lang="{meta.language}">\n'
        '  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
        f'    <dc:identifier id="BookId">urn:uuid:{book_uuid}</dc:identifier>\n'
        f'    <dc:title>{html.escape(meta.title)}</dc:title>\n'
        f'    <dc:creator>{html.escape(meta.author)}</dc:creator>\n'
        f'    <dc:language>{meta.language}</dc:language>\n'
        f'{desc_xml}{date_xml}'
        '    <meta property="dcterms:modified">2026-01-01T00:00:00Z</meta>\n'
        '    <meta name="cover" content="cover-image"/>\n'
        '  </metadata>\n'
        '  <manifest>\n'
        + "\n".join(manifest_items)
        + '\n  </manifest>\n'
        '  <spine toc="ncx">\n'
        + "\n".join(spine_items)
        + '\n  </spine>\n'
        '  <guide>\n'
        '    <reference type="cover" title="封面" href="Text/cover.xhtml"/>\n'
        f'    <reference type="text" title="正文" href="Text/{first_text}"/>\n'
        '  </guide>\n'
        '</package>\n'
    )

    container_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
        '  <rootfiles>\n'
        '    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>\n'
        '  </rootfiles>\n'
        '</container>\n'
    )

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with zipfile.ZipFile(output_path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", container_xml, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/content.opf", content_opf, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/toc.ncx", toc_ncx, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/Styles/style.css", stylesheet, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/Images/cover.jpg", cover_bytes, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/Text/cover.xhtml", cover_xhtml, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/Text/nav.xhtml", nav_xhtml, compress_type=zipfile.ZIP_DEFLATED)
        for img in images:
            zf.writestr(f"OEBPS/Images/{img.filename}", img.data, compress_type=zipfile.ZIP_DEFLATED)
        for c in chapters:
            xhtml = wrap_xhtml(c.title, c.body_html, body_class=c.body_class, lang=meta.language)
            zf.writestr(f"OEBPS/Text/{c.filename}", xhtml, compress_type=zipfile.ZIP_DEFLATED)

    return output_path


# ---------------------------------------------------------------------------
# Strict EPUB Validator
# ---------------------------------------------------------------------------

def validate_epub(epub_path: str) -> Dict[str, object]:
    errors = []
    with zipfile.ZipFile(epub_path, "r") as zf:
        infos = zf.infolist()
        if not infos or infos[0].filename != "mimetype":
            errors.append("First ZIP entry must be 'mimetype'")
        elif infos[0].compress_type != zipfile.ZIP_STORED:
            errors.append("'mimetype' must be uncompressed (ZIP_STORED)")
        elif zf.read("mimetype") != b"application/epub+zip":
            errors.append("'mimetype' content must be 'application/epub+zip'")

        names = set(zf.namelist())
        xml_files = [n for n in names if n.endswith((".xml", ".xhtml", ".opf", ".ncx"))]
        for xf in sorted(xml_files):
            try:
                etree.fromstring(zf.read(xf))
            except Exception as exc:
                errors.append(f"XML parse error in {xf}: {exc}")

        # Check internal href / src links
        for xf in sorted(n for n in names if n.startswith("OEBPS/Text/") and n.endswith(".xhtml")):
            data = zf.read(xf).decode("utf-8")
            for attr in ("href", "src"):
                for m in re.finditer(rf'{attr}="([^"]+)"', data):
                    val = m.group(1).split("#")[0]
                    if not val or val.startswith(("http://", "https://", "mailto:", "data:")):
                        continue
                    target = "OEBPS/" + val[3:] if val.startswith("../") else "OEBPS/Text/" + val
                    if target not in names:
                        errors.append(f"Broken {attr} in {xf}: {val} -> {target}")

    return {
        "valid": len(errors) == 0,
        "xml_files_checked": len(xml_files),
        "size_kb": round(os.path.getsize(epub_path) / 1024, 1),
        "errors": errors,
    }
