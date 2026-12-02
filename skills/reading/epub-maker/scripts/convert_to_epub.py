#!/usr/bin/env python3
"""
Multi-format to EPUB3 converter optimized for WeChat Reading (微信读书).
Supports: PDF (.pdf), TXT (.txt), Markdown (.md / folder), Word (.docx),
PowerPoint (.pptx), and Images (.jpg/.png/.webp / folder).

v1.1.0:
  - Cross-platform Windows/macOS/Linux UTF-8 console & path safety
  - 3-tier OCR engine routing (Cloud VLM API / macOS Apple Vision / RapidOCR)
  - Optional layout-aware scanned-page illustration extraction (--scan-figures)
"""

import argparse
import base64
from collections import Counter
import html
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from typing import List, Optional, Tuple

# Ensure Windows GBK consoles never crash when printing Unicode / CJK symbols
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from epub_builder import (
    BookImage,
    BookMeta,
    Chapter,
    build_epub_file,
    optimize_content_image,
    validate_epub,
)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif"}

CHAPTER_TITLE_RE = re.compile(
    r"^(?:"
    r"第[一二三四五六七八九十百千万零〇\d]+\s*[章节回部卷篇节集讲课]\b.*|"
    r"(?:前言|序言|序|自序|导读|导言|引子|楔子|后记|尾声|结语|致谢|附录\s*[A-Za-z0-9一二三四五六七八九十]*|番外\s*\d*)(?:[：:\s].*)?|"
    r"(?:Chapter|CHAPTER|Part|PART|Section|Appendix|Prologue|Epilogue)\s+[A-Za-z0-9IVXivx]+.*"
    r")$"
)


def natural_sort_key(path: str):
    name = os.path.basename(path)
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", name)]


def read_text_auto_encoding(path: str) -> str:
    with open(path, "rb") as f:
        raw = f.read()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk", "big5", "utf-16"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def clean_inline_text(text: str) -> str:
    text = text.replace("\u00a0", " ").replace("\u3000", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


# ---------------------------------------------------------------------------
# OCR Backends (Tier 2: Cloud VLM API | Tier 3: macOS Vision / RapidOCR)
# Note: Tier 1 (Host Agent built-in cloud vision) hands clean Markdown directly
# to convert_markdown(), requiring zero OCR packages on the user's machine.
# ---------------------------------------------------------------------------

VISION_SWIFT_SRC = r"""
import Foundation
import Vision
import AppKit

struct OcrLine: Codable { let text: String; let x0: Double; let y0: Double; let x1: Double; let y1: Double }
struct PageResult: Codable { let file: String; let lines: [OcrLine] }

func ocrImage(path: String) -> PageResult {
    let url = URL(fileURLWithPath: path)
    guard let img = NSImage(contentsOf: url),
          let cgImg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
        return PageResult(file: path, lines: [])
    }
    let w = Double(cgImg.width), h = Double(cgImg.height)
    var out: [OcrLine] = []
    let req = VNRecognizeTextRequest { request, error in
        guard error == nil, let obs = request.results as? [VNRecognizedTextObservation] else { return }
        for o in obs {
            guard let top = o.topCandidates(1).first else { continue }
            let b = o.boundingBox
            out.append(OcrLine(text: top.string, x0: b.origin.x * w, y0: (1.0 - b.origin.y - b.size.height) * h,
                               x1: (b.origin.x + b.size.width) * w, y1: (1.0 - b.origin.y) * h))
        }
    }
    req.recognitionLevel = .accurate
    req.recognitionLanguages = ["zh-Hans", "zh-Hant", "en-US"]
    req.usesLanguageCorrection = true
    try? VNImageRequestHandler(cgImage: cgImg, options: [:]).perform([req])
    out.sort { abs($0.y0 - $1.y0) > 12 ? $0.y0 < $1.y0 : $0.x0 < $1.x0 }
    return PageResult(file: path, lines: out)
}

let files = Array(CommandLine.arguments.dropFirst())
var results = Array<PageResult?>(repeating: nil, count: files.count)
let lock = NSLock()
DispatchQueue.concurrentPerform(iterations: files.count) { idx in
    let r = ocrImage(path: files[idx])
    lock.lock(); results[idx] = r; lock.unlock()
}
if let data = try? JSONEncoder().encode(results.compactMap { $0 }),
   let s = String(data: data, encoding: .utf8) { print(s) }
"""


def _get_macos_vision_bin() -> Optional[str]:
    if platform.system() != "Darwin" or not shutil.which("swiftc"):
        return None
    cache_dir = os.path.expanduser("~/.cache/epub-maker")
    os.makedirs(cache_dir, exist_ok=True)
    bin_path = os.path.join(cache_dir, "vision_ocr_v1")
    if os.path.exists(bin_path):
        return bin_path
    src_path = os.path.join(cache_dir, "vision_ocr_v1.swift")
    with open(src_path, "w", encoding="utf-8") as f:
        f.write(VISION_SWIFT_SRC)
    res = subprocess.run(["swiftc", "-O", src_path, "-o", bin_path], capture_output=True, text=True)
    return bin_path if res.returncode == 0 else None


def _ocr_cloud_api(img_bytes: bytes) -> List[str]:
    """Optional OpenAI-compatible Vision API (supports DashScope Qwen-VL / OpenAI / compatible endpoints)."""
    api_key = os.environ.get("EPUB_OCR_API_KEY") or os.environ.get("DASHSCOPE_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Cloud OCR API requested but EPUB_OCR_API_KEY / DASHSCOPE_API_KEY / OPENAI_API_KEY is not set.")
    if os.environ.get("EPUB_OCR_API_BASE"):
        base_url = os.environ["EPUB_OCR_API_BASE"].rstrip("/")
    elif os.environ.get("DASHSCOPE_API_KEY") and not os.environ.get("OPENAI_API_KEY"):
        base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    else:
        base_url = "https://api.openai.com/v1"
    model = os.environ.get("EPUB_OCR_MODEL") or ("qwen-vl-plus" if "dashscope" in base_url else "gpt-4o-mini")
    b64 = base64.b64encode(img_bytes).decode("ascii")
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "请准确识别图片中的正文文字，保持原有段落与章节标题，忽略页眉页码与水印，只输出纯文本，不要添加任何解释。"},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                ],
            }
        ],
    }
    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = data["choices"][0]["message"]["content"]
    return [clean_inline_text(ln) for ln in content.splitlines() if clean_inline_text(ln)]


def _ocr_rapidocr_bytes(img_bytes: bytes) -> List[str]:
    from rapidocr_onnxruntime import RapidOCR

    if not hasattr(_ocr_rapidocr_bytes, "_engine"):
        _ocr_rapidocr_bytes._engine = RapidOCR()
    result, _ = _ocr_rapidocr_bytes._engine(img_bytes)
    if not result:
        return []
    items = sorted(result, key=lambda r: (r[0][0][1], r[0][0][0]))
    return [clean_inline_text(r[1]) for r in items if clean_inline_text(r[1])]


def _ocr_batch_images(img_bytes_list: List[bytes], engine: str = "auto") -> List[List[str]]:
    """Run OCR on a list of page images using the best available backend."""
    if engine == "cloud-api":
        return [_ocr_cloud_api(b) for b in img_bytes_list]

    if engine in ("auto", "vision"):
        vbin = _get_macos_vision_bin()
        if vbin:
            with tempfile.TemporaryDirectory() as tmpd:
                paths = []
                for idx, b in enumerate(img_bytes_list):
                    p = os.path.join(tmpd, f"p{idx:05d}.png")
                    with open(p, "wb") as f:
                        f.write(b)
                    paths.append(p)
                res = subprocess.run([vbin] + paths, capture_output=True, text=True)
                if res.returncode == 0 and res.stdout.strip():
                    parsed = json.loads(res.stdout)
                    by_f = {os.path.basename(item["file"]): [clean_inline_text(l["text"]) for l in item["lines"] if clean_inline_text(l["text"])] for item in parsed}
                    return [by_f.get(os.path.basename(p), []) for p in paths]
        if engine == "vision":
            raise RuntimeError("macOS Apple Vision OCR is only available on macOS with swiftc installed.")

    # Fallback: RapidOCR (cross-platform Windows / Linux / macOS)
    return [_ocr_rapidocr_bytes(b) for b in img_bytes_list]


def _extract_scan_figures_from_page(img_bytes: bytes, page_no: int) -> List[Tuple[bytes, str, str]]:
    """
    Lightweight OpenCV graphic-region detector for scanned book pages.
    Returns list of (opt_bytes, media_type, ext) for detected diagrams/illustrations.
    Gracefully returns [] if cv2/numpy are not installed.
    """
    try:
        import cv2
        import numpy as np
        from PIL import Image
    except ImportError:
        return []

    im = Image.open(io.BytesIO(img_bytes)).convert("L")
    arr = np.array(im)
    H, W = arr.shape
    # Ignore top 8% running header band and light gray watermarks (> 185)
    top_cut = int(H * 0.08)
    body = arr[top_cut:, :].copy()
    body[body > 225] = 255
    ink = (body < 175).astype(np.uint8) * 255

    # Horizontal projection to find tall contiguous non-text graphic bands (>= 110px tall)
    row_ink = (ink > 0).sum(axis=1) > max(4, int(W * 0.005))
    bands = []
    start = None
    for y, has_ink in enumerate(row_ink):
        if has_ink and start is None:
            start = y
        elif not has_ink and start is not None:
            if y - start >= 110:
                bands.append((start, y))
            start = None
    if start is not None and len(row_ink) - start >= 110:
        bands.append((start, len(row_ink)))

    out = []
    for y0, y1 in bands:
        sub = ink[y0:y1, :]
        xs = np.where((sub > 0).sum(axis=0) > 2)[0]
        if len(xs) == 0:
            continue
        x0, x1 = max(0, int(xs.min()) - 10), min(W, int(xs.max()) + 10)
        if (x1 - x0) < 120:
            continue
        crop = body[max(0, y0 - 8):min(body.shape[0], y1 + 8), x0:x1]
        buf = io.BytesIO()
        Image.fromarray(crop).convert("RGB").save(buf, format="PNG")
        out.append(optimize_content_image(buf.getvalue(), max_dim=1400, quality=88))
    return out


# ---------------------------------------------------------------------------
# 1. TXT Converter
# ---------------------------------------------------------------------------

def convert_txt(input_path: str, meta: BookMeta) -> Tuple[List[Chapter], List[BookImage], Optional[bytes]]:
    text = read_text_auto_encoding(input_path)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    raw_lines = text.split("\n")

    sections: List[Tuple[str, List[str]]] = []
    cur_title = meta.title
    cur_paras: List[str] = []

    for line in raw_lines:
        s = clean_inline_text(line)
        if not s:
            continue
        if len(s) <= 45 and CHAPTER_TITLE_RE.match(s):
            if cur_paras or sections:
                sections.append((cur_title, cur_paras))
            cur_title = s
            cur_paras = []
        else:
            cur_paras.append(s)

    if cur_paras or not sections:
        sections.append((cur_title, cur_paras))

    if len(sections) > 1 and not sections[0][1]:
        sections = sections[1:]

    chapters: List[Chapter] = []
    for idx, (title, paras) in enumerate(sections, 1):
        body_parts = [f"<h1>{html.escape(title)}</h1>"]
        for p in paras:
            if p in ("***", "---", "* * *", "———"):
                body_parts.append('<hr class="section-divider"/>')
            else:
                body_parts.append(f"<p>{html.escape(p)}</p>")
        chapters.append(
            Chapter(
                id=f"ch{idx:03d}",
                filename=f"ch{idx:03d}.xhtml",
                title=title,
                body_html="\n".join(body_parts),
            )
        )
    return chapters, [], None


# ---------------------------------------------------------------------------
# 2. Markdown Converter (single .md or folder of .md)
# ---------------------------------------------------------------------------

def _embed_local_md_images(html_str: str, base_dir: str, images: List[BookImage]) -> str:
    def repl(m):
        src = m.group(1)
        if src.startswith(("http://", "https://", "data:", "../Images/")):
            return m.group(0)
        abs_p = os.path.normpath(os.path.join(base_dir, src))
        if not os.path.exists(abs_p):
            return m.group(0)
        with open(abs_p, "rb") as f:
            raw_bytes = f.read()
        opt_bytes, mtype, ext = optimize_content_image(raw_bytes)
        img_id = f"img{len(images) + 1:04d}"
        fname = f"{img_id}{ext}"
        images.append(BookImage(id=img_id, filename=fname, media_type=mtype, data=opt_bytes))
        return f'src="../Images/{fname}"'

    return re.sub(r'src="([^"]+)"', repl, html_str)


def _xhtml_fix_void_tags(html_str: str) -> str:
    html_str = re.sub(r"<(br|hr)(\s[^>]*)?(?<!/)>", r"<\1\2/>", html_str)
    html_str = re.sub(r"<img([^>]*?)(?<!/)>", r"<img\1/>", html_str)
    return html_str


def convert_markdown(input_path: str, meta: BookMeta) -> Tuple[List[Chapter], List[BookImage], Optional[bytes]]:
    import markdown as md_lib

    images: List[BookImage] = []
    chapters: List[Chapter] = []

    md_files = []
    if os.path.isdir(input_path):
        for fn in sorted(os.listdir(input_path), key=natural_sort_key):
            if fn.lower().endswith(".md"):
                md_files.append(os.path.join(input_path, fn))
    else:
        md_files = [input_path]

    def md_to_xhtml(md_text: str, base_dir: str) -> str:
        raw_html = md_lib.markdown(
            md_text,
            extensions=["extra", "tables", "fenced_code", "sane_lists"],
        )
        raw_html = _embed_local_md_images(raw_html, base_dir, images)
        return _xhtml_fix_void_tags(raw_html)

    if len(md_files) > 1:
        for idx, mf in enumerate(md_files, 1):
            txt = read_text_auto_encoding(mf)
            m = re.search(r"^#\s+(.+)$", txt, re.M)
            title = m.group(1).strip() if m else os.path.splitext(os.path.basename(mf))[0]
            body = md_to_xhtml(txt, os.path.dirname(mf))
            if not m:
                body = f"<h1>{html.escape(title)}</h1>\n" + body
            chapters.append(Chapter(id=f"ch{idx:03d}", filename=f"ch{idx:03d}.xhtml", title=title, body_html=body))
    else:
        mf = md_files[0]
        txt = read_text_auto_encoding(mf)
        base_dir = os.path.dirname(mf)
        chunks: List[Tuple[str, List[str]]] = []
        in_code = False
        cur_title = meta.title
        cur_lines: List[str] = []
        for line in txt.splitlines():
            if line.strip().startswith("```"):
                in_code = not in_code
            if not in_code and re.match(r"^#\s+\S", line):
                if cur_lines:
                    chunks.append((cur_title, cur_lines))
                cur_title = line.lstrip("#").strip()
                cur_lines = [line]
            else:
                cur_lines.append(line)
        if cur_lines:
            chunks.append((cur_title, cur_lines))
        if len(chunks) > 1 and not "\n".join(chunks[0][1]).strip():
            chunks = chunks[1:]

        for idx, (title, lines) in enumerate(chunks, 1):
            body = md_to_xhtml("\n".join(lines), base_dir)
            if "<h1>" not in body:
                body = f"<h1>{html.escape(title)}</h1>\n" + body
            chapters.append(Chapter(id=f"ch{idx:03d}", filename=f"ch{idx:03d}.xhtml", title=title, body_html=body))

    return chapters, images, None


# ---------------------------------------------------------------------------
# 3. Word (.docx) Converter
# ---------------------------------------------------------------------------

def convert_docx(input_path: str, meta: BookMeta) -> Tuple[List[Chapter], List[BookImage], Optional[bytes]]:
    import docx
    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = docx.Document(input_path)
    images: List[BookImage] = []
    rel_to_img: dict = {}

    for rId, rel in doc.part.rels.items():
        if "image" in rel.reltype:
            try:
                blob = rel.target_part.blob
                opt_bytes, mtype, ext = optimize_content_image(blob)
                img_id = f"img{len(images) + 1:04d}"
                fname = f"{img_id}{ext}"
                images.append(BookImage(id=img_id, filename=fname, media_type=mtype, data=opt_bytes))
                rel_to_img[rId] = fname
            except Exception:
                continue

    def render_runs(para) -> str:
        parts = []
        for run in para.runs:
            for blip in run._element.findall(".//" + qn("a:blip")):
                embed = blip.get(qn("r:embed"))
                if embed and embed in rel_to_img:
                    parts.append(f'<figure><img src="../Images/{rel_to_img[embed]}" alt=""/></figure>')
            txt = run.text
            if not txt:
                continue
            esc = html.escape(txt)
            if run.bold and run.italic:
                parts.append(f"<strong><em>{esc}</em></strong>")
            elif run.bold:
                parts.append(f"<strong>{esc}</strong>")
            elif run.italic:
                parts.append(f"<em>{esc}</em>")
            else:
                parts.append(esc)
        return "".join(parts).strip()

    sections: List[Tuple[str, List[str]]] = []
    cur_title = meta.title
    cur_blocks: List[str] = []
    in_list = False

    def close_list():
        nonlocal in_list
        if in_list:
            cur_blocks.append("</ul>")
            in_list = False

    for child in doc.element.body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            para = Paragraph(child, doc)
            style_name = (para.style.name or "").lower() if para.style else ""
            rendered = render_runs(para)
            plain = para.text.strip()
            if not rendered:
                continue
            if style_name.startswith("heading 1") or style_name in ("标题 1", "title"):
                close_list()
                if cur_blocks:
                    sections.append((cur_title, cur_blocks))
                cur_title = plain or cur_title
                cur_blocks = [f"<h1>{html.escape(cur_title)}</h1>"]
            elif style_name.startswith("heading 2") or style_name == "标题 2":
                close_list()
                cur_blocks.append(f'<h2 class="accent-heading">{html.escape(plain)}</h2>')
            elif style_name.startswith("heading 3") or style_name == "标题 3":
                close_list()
                cur_blocks.append(f"<h3>{html.escape(plain)}</h3>")
            elif "quote" in style_name or "引用" in style_name:
                close_list()
                cur_blocks.append(f"<blockquote><p>{rendered}</p></blockquote>")
            elif "list" in style_name or "项目符号" in style_name:
                if not in_list:
                    cur_blocks.append("<ul>")
                    in_list = True
                cur_blocks.append(f"  <li>{rendered}</li>")
            else:
                close_list()
                if rendered.startswith("<figure>") and rendered.endswith("</figure>"):
                    cur_blocks.append(rendered)
                else:
                    cur_blocks.append(f"<p>{rendered}</p>")
        elif tag == "tbl":
            close_list()
            tbl = Table(child, doc)
            rows_html = []
            for r_idx, row in enumerate(tbl.rows):
                cell_tag = "th" if r_idx == 0 else "td"
                cells = "".join(f"<{cell_tag}>{html.escape(c.text.strip())}</{cell_tag}>" for c in row.cells)
                rows_html.append(f"  <tr>{cells}</tr>")
            if rows_html:
                cur_blocks.append("<table>\n" + "\n".join(rows_html) + "\n</table>")

    close_list()
    if cur_blocks or not sections:
        sections.append((cur_title, cur_blocks))

    chapters: List[Chapter] = []
    for idx, (title, blocks) in enumerate(sections, 1):
        body = "\n".join(blocks)
        if "<h1>" not in body:
            body = f"<h1>{html.escape(title)}</h1>\n" + body
        chapters.append(Chapter(id=f"ch{idx:03d}", filename=f"ch{idx:03d}.xhtml", title=title, body_html=body))

    return chapters, images, None


# ---------------------------------------------------------------------------
# 4. PowerPoint (.pptx) Converter
# ---------------------------------------------------------------------------

def convert_pptx(input_path: str, meta: BookMeta) -> Tuple[List[Chapter], List[BookImage], Optional[bytes]]:
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    prs = Presentation(input_path)
    images: List[BookImage] = []
    chapters: List[Chapter] = []

    for s_idx, slide in enumerate(prs.slides, 1):
        slide_title = ""
        if slide.shapes.title and slide.shapes.title.text.strip():
            slide_title = clean_inline_text(slide.shapes.title.text)
        if not slide_title:
            slide_title = f"第 {s_idx} 页"

        parts = [
            f'<p class="kicker">SLIDE {s_idx:02d}</p>',
            f"<h1>{html.escape(slide_title)}</h1>",
        ]

        shapes = sorted(slide.shapes, key=lambda sh: (getattr(sh, "top", 0) or 0, getattr(sh, "left", 0) or 0))
        for sh in shapes:
            if slide.shapes.title is not None and sh == slide.shapes.title:
                continue
            if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    opt_bytes, mtype, ext = optimize_content_image(sh.image.blob)
                    img_id = f"img{len(images) + 1:04d}"
                    fname = f"{img_id}{ext}"
                    images.append(BookImage(id=img_id, filename=fname, media_type=mtype, data=opt_bytes))
                    parts.append(f'<figure><img src="../Images/{fname}" alt=""/></figure>')
                except Exception:
                    pass
            elif sh.has_table:
                rows_html = []
                for r_idx, row in enumerate(sh.table.rows):
                    ctag = "th" if r_idx == 0 else "td"
                    cells = "".join(f"<{ctag}>{html.escape(c.text.strip())}</{ctag}>" for c in row.cells)
                    rows_html.append(f"  <tr>{cells}</tr>")
                if rows_html:
                    parts.append("<table>\n" + "\n".join(rows_html) + "\n</table>")
            elif sh.has_text_frame:
                list_items = []
                for p in sh.text_frame.paragraphs:
                    txt = clean_inline_text(p.text)
                    if not txt:
                        continue
                    run_html = []
                    for r in p.runs:
                        rt = r.text
                        if not rt:
                            continue
                        esc = html.escape(rt)
                        if r.font.bold:
                            run_html.append(f"<strong>{esc}</strong>")
                        elif r.font.italic:
                            run_html.append(f"<em>{esc}</em>")
                        else:
                            run_html.append(esc)
                    rendered = "".join(run_html).strip() or html.escape(txt)
                    if p.level > 0:
                        list_items.append(f"  <li>{rendered}</li>")
                    else:
                        if list_items:
                            parts.append("<ul>\n" + "\n".join(list_items) + "\n</ul>")
                            list_items = []
                        parts.append(f"<p>{rendered}</p>")
                if list_items:
                    parts.append("<ul>\n" + "\n".join(list_items) + "\n</ul>")

        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes_txt = slide.notes_slide.notes_text_frame.text.strip()
            if notes_txt:
                note_paras = "\n".join(
                    f"  <p>{html.escape(clean_inline_text(line))}</p>"
                    for line in notes_txt.splitlines()
                    if clean_inline_text(line)
                )
                if note_paras:
                    parts.append(
                        '<div class="speaker-notes">\n'
                        '  <p class="speaker-notes-label">演讲备注</p>\n'
                        f'{note_paras}\n'
                        '</div>'
                    )

        chapters.append(
            Chapter(
                id=f"slide{s_idx:03d}",
                filename=f"slide{s_idx:03d}.xhtml",
                title=slide_title,
                body_html="\n".join(parts),
            )
        )

    return chapters, images, None


# ---------------------------------------------------------------------------
# 5. Images Converter (Gallery / Illustrated mode OR OCR Text mode)
# ---------------------------------------------------------------------------

def convert_images(
    input_paths: List[str],
    meta: BookMeta,
    image_mode: str = "gallery",
    ocr_engine: str = "auto",
) -> Tuple[List[Chapter], List[BookImage], Optional[bytes]]:
    files: List[str] = []
    for p in input_paths:
        if os.path.isdir(p):
            for fn in sorted(os.listdir(p), key=natural_sort_key):
                if os.path.splitext(fn)[1].lower() in IMAGE_EXTS:
                    files.append(os.path.join(p, fn))
        elif os.path.splitext(p)[1].lower() in IMAGE_EXTS:
            files.append(p)

    if not files:
        raise ValueError("No supported image files found.")

    images: List[BookImage] = []
    chapters: List[Chapter] = []
    with open(files[0], "rb") as f:
        first_bytes = f.read()
    cover_bytes = first_bytes if image_mode == "gallery" else None

    if image_mode == "ocr":
        raw_list = []
        for fp in files:
            with open(fp, "rb") as f:
                raw_list.append(f.read())
        pages_lines = _ocr_batch_images(raw_list, engine=ocr_engine)
        all_lines = [ln for pl in pages_lines for ln in pl]
        paras = []
        buf = ""
        for ln in all_lines:
            if len(ln) <= 35 and CHAPTER_TITLE_RE.match(ln):
                if buf:
                    paras.append(buf)
                    buf = ""
                paras.append(f"##H1##{ln}")
            else:
                buf += ln
                if ln[-1] in "。！？…；”」":
                    paras.append(buf)
                    buf = ""
        if buf:
            paras.append(buf)

        cur_title = meta.title
        cur_blocks = [f"<h1>{html.escape(cur_title)}</h1>"]
        ch_idx = 1
        for p in paras:
            if p.startswith("##H1##"):
                if len(cur_blocks) > 1:
                    chapters.append(Chapter(id=f"ch{ch_idx:03d}", filename=f"ch{ch_idx:03d}.xhtml", title=cur_title, body_html="\n".join(cur_blocks)))
                    ch_idx += 1
                cur_title = p[6:]
                cur_blocks = [f"<h1>{html.escape(cur_title)}</h1>"]
            else:
                cur_blocks.append(f"<p>{html.escape(p)}</p>")
        if cur_blocks:
            chapters.append(Chapter(id=f"ch{ch_idx:03d}", filename=f"ch{ch_idx:03d}.xhtml", title=cur_title, body_html="\n".join(cur_blocks)))
    else:
        for idx, fp in enumerate(files, 1):
            with open(fp, "rb") as f:
                raw_bytes = f.read()
            opt_bytes, mtype, ext = optimize_content_image(raw_bytes, max_dim=1800, quality=88)
            img_id = f"img{idx:04d}"
            fname = f"{img_id}{ext}"
            images.append(BookImage(id=img_id, filename=fname, media_type=mtype, data=opt_bytes))
            title = f"第 {idx} 页"
            body = f'<div class="gallery-wrap"><img src="../Images/{fname}" alt="{html.escape(title)}"/></div>'
            chapters.append(
                Chapter(
                    id=f"page{idx:04d}",
                    filename=f"page{idx:04d}.xhtml",
                    title=title,
                    body_html=body,
                    body_class="gallery-page",
                )
            )

    return chapters, images, cover_bytes


# ---------------------------------------------------------------------------
# 6. PDF Converter (Digital Text + Embedded Images + 3-Tier OCR + Scan Figures)
# ---------------------------------------------------------------------------

def convert_pdf(
    input_path: str,
    meta: BookMeta,
    pdf_mode: str = "auto",
    ocr_engine: str = "auto",
    scan_figures: bool = True,
) -> Tuple[List[Chapter], List[BookImage], Optional[bytes]]:
    import fitz

    doc = fitz.open(input_path)
    total_pages = len(doc)

    cover_pix = doc[0].get_pixmap(dpi=220)
    cover_bytes = cover_pix.tobytes("png")

    sample_pages = min(total_pages, 10)
    avg_chars = sum(len(doc[i].get_text("text").strip()) for i in range(sample_pages)) / max(1, sample_pages)
    is_scanned = avg_chars < 20

    if pdf_mode == "image":
        images: List[BookImage] = []
        chapters: List[Chapter] = []
        for i in range(total_pages):
            pix = doc[i].get_pixmap(dpi=180)
            opt_bytes, mtype, ext = optimize_content_image(pix.tobytes("png"), max_dim=1800, quality=86)
            img_id = f"page_img{i + 1:04d}"
            fname = f"{img_id}{ext}"
            images.append(BookImage(id=img_id, filename=fname, media_type=mtype, data=opt_bytes))
            chapters.append(
                Chapter(
                    id=f"p{i + 1:04d}",
                    filename=f"p{i + 1:04d}.xhtml",
                    title=f"第 {i + 1} 页",
                    body_html=f'<div class="gallery-wrap"><img src="../Images/{fname}" alt="第 {i + 1} 页"/></div>',
                    body_class="gallery-page",
                )
            )
        return chapters, images, cover_bytes

    if pdf_mode == "ocr" or (pdf_mode == "auto" and is_scanned):
        page_pngs = [doc[i].get_pixmap(dpi=180).tobytes("png") for i in range(total_pages)]
        pages_lines = _ocr_batch_images(page_pngs, engine=ocr_engine)

        images = []
        chapters = []
        cur_title = meta.title
        cur_blocks = [f"<h1>{html.escape(cur_title)}</h1>"]
        buf = ""
        ch_idx = 1

        for p_idx, lines in enumerate(pages_lines):
            if scan_figures:
                figs = _extract_scan_figures_from_page(page_pngs[p_idx], p_idx + 1)
                for f_i, (opt_b, mtype, ext) in enumerate(figs, 1):
                    img_id = f"fig_p{p_idx + 1:04d}_{f_i}"
                    fname = f"{img_id}{ext}"
                    images.append(BookImage(id=img_id, filename=fname, media_type=mtype, data=opt_b))
                    if buf:
                        cur_blocks.append(f"<p>{html.escape(buf)}</p>")
                        buf = ""
                    cur_blocks.append(f'<figure class="scan-fig"><img src="../Images/{fname}" alt=""/></figure>')

            for ln in lines:
                s = clean_inline_text(ln)
                if not s or re.match(r"^\d{1,4}$", s):
                    continue
                if len(s) <= 40 and CHAPTER_TITLE_RE.match(s):
                    if buf:
                        cur_blocks.append(f"<p>{html.escape(buf)}</p>")
                        buf = ""
                    if len(cur_blocks) > 1:
                        chapters.append(Chapter(id=f"ch{ch_idx:03d}", filename=f"ch{ch_idx:03d}.xhtml", title=cur_title, body_html="\n".join(cur_blocks)))
                        ch_idx += 1
                    cur_title = s
                    cur_blocks = [f"<h1>{html.escape(cur_title)}</h1>"]
                else:
                    buf += s
                    if s[-1] in "。！？…；”」":
                        cur_blocks.append(f"<p>{html.escape(buf)}</p>")
                        buf = ""
        if buf:
            cur_blocks.append(f"<p>{html.escape(buf)}</p>")
        chapters.append(Chapter(id=f"ch{ch_idx:03d}", filename=f"ch{ch_idx:03d}.xhtml", title=cur_title, body_html="\n".join(cur_blocks)))
        return chapters, images, cover_bytes

    # Digital text PDF extraction
    size_counts = Counter()
    top_headers = Counter()
    bottom_footers = Counter()
    for i in range(total_pages):
        page = doc[i]
        ph = page.rect.height
        for b in page.get_text("dict")["blocks"]:
            if b["type"] != 0:
                continue
            for l in b["lines"]:
                txt = "".join(s["text"] for s in l["spans"]).strip()
                if not txt:
                    continue
                if l["bbox"][1] < ph * 0.08:
                    top_headers[txt] += 1
                elif l["bbox"][3] > ph * 0.92:
                    bottom_footers[txt] += 1
                for s in l["spans"]:
                    t = s["text"].strip()
                    if t:
                        size_counts[round(s["size"], 1)] += len(t)

    body_size = size_counts.most_common(1)[0][0] if size_counts else 11.0
    h1_threshold = body_size * 1.45
    h2_threshold = body_size * 1.15
    repeated_headers = {k for k, v in top_headers.items() if v >= max(3, total_pages * 0.2)}
    repeated_footers = {k for k, v in bottom_footers.items() if v >= max(3, total_pages * 0.2)}

    toc = doc.get_toc()
    toc_starts = {}
    if toc:
        for lvl, t_title, pno in toc:
            if lvl <= 2 and 1 <= pno <= total_pages and pno not in toc_starts:
                toc_starts[pno] = (lvl, t_title.strip())

    images = []
    seen_img_xrefs = set()
    sections: List[Tuple[str, List[str]]] = []
    cur_title = meta.title
    cur_blocks: List[str] = []
    pending_para = ""

    def flush_para():
        nonlocal pending_para
        if pending_para.strip():
            cur_blocks.append(f"<p>{pending_para.strip()}</p>")
        pending_para = ""

    for p_idx in range(total_pages):
        pno = p_idx + 1
        page = doc[p_idx]
        ph = page.rect.height

        if pno == 1 and total_pages > 3 and len(page.get_text("text").strip()) < 120:
            continue

        if pno in toc_starts and toc_starts[pno][0] == 1:
            flush_para()
            if cur_blocks:
                sections.append((cur_title, cur_blocks))
            cur_title = toc_starts[pno][1]
            cur_blocks = [f"<h1>{html.escape(cur_title)}</h1>"]

        for img_info in page.get_images(full=True):
            xref = img_info[0]
            if xref in seen_img_xrefs:
                continue
            seen_img_xrefs.add(xref)
            try:
                base = doc.extract_image(xref)
                if base["width"] < 60 or base["height"] < 60:
                    continue
                opt_bytes, mtype, ext = optimize_content_image(base["image"])
                img_id = f"img{len(images) + 1:04d}"
                fname = f"{img_id}{ext}"
                images.append(BookImage(id=img_id, filename=fname, media_type=mtype, data=opt_bytes))
                flush_para()
                cur_blocks.append(f'<figure><img src="../Images/{fname}" alt=""/></figure>')
            except Exception:
                continue

        d = page.get_text("dict")
        for b in d["blocks"]:
            if b["type"] != 0:
                continue
            for l in b["lines"]:
                y0, y1 = l["bbox"][1], l["bbox"][3]
                raw_txt = "".join(s["text"] for s in l["spans"]).strip()
                if not raw_txt:
                    continue
                if y0 < ph * 0.08 and (raw_txt in repeated_headers or re.match(r"^\d{1,4}$", raw_txt)):
                    continue
                if y1 > ph * 0.92 and (raw_txt in repeated_footers or re.match(r"^[-—\s]*\d{1,4}[-—\s]*$", raw_txt)):
                    continue

                dom_size = max((round(s["size"], 1) for s in l["spans"] if s["text"].strip()), default=body_size)

                if (dom_size >= h1_threshold and len(raw_txt) <= 50) or (
                    not toc_starts and len(raw_txt) <= 45 and CHAPTER_TITLE_RE.match(raw_txt)
                ):
                    flush_para()
                    if cur_blocks and raw_txt != cur_title:
                        sections.append((cur_title, cur_blocks))
                        cur_title = raw_txt
                        cur_blocks = [f"<h1>{html.escape(cur_title)}</h1>"]
                    elif not cur_blocks:
                        cur_title = raw_txt
                        cur_blocks = [f"<h1>{html.escape(cur_title)}</h1>"]
                    continue

                if dom_size >= h2_threshold and len(raw_txt) <= 55:
                    flush_para()
                    cur_blocks.append(f'<h2 class="accent-heading">{html.escape(raw_txt)}</h2>')
                    continue

                span_parts = []
                for s in l["spans"]:
                    st = s["text"]
                    if not st:
                        continue
                    esc = html.escape(st)
                    flags = s["flags"]
                    is_bold = bool(flags & 16) or ("bold" in s["font"].lower())
                    is_italic = bool(flags & 2) or ("italic" in s["font"].lower())
                    if is_bold and is_italic:
                        span_parts.append(f"<strong><em>{esc}</em></strong>")
                    elif is_bold:
                        span_parts.append(f"<strong>{esc}</strong>")
                    elif is_italic:
                        span_parts.append(f"<em>{esc}</em>")
                    else:
                        span_parts.append(esc)
                line_html = "".join(span_parts).strip()

                if pending_para:
                    last_plain = re.sub(r"<[^>]+>", "", pending_para)
                    need_sp = bool(re.match(r"[A-Za-z0-9]$", last_plain)) and bool(re.match(r"^[A-Za-z0-9]", raw_txt))
                    pending_para += (" " if need_sp else "") + line_html
                else:
                    pending_para = line_html

                if raw_txt[-1] in "。！？：；…”」》.!?:":
                    flush_para()

    flush_para()
    if cur_blocks or not sections:
        sections.append((cur_title, cur_blocks))

    chapters: List[Chapter] = []
    for idx, (title, blocks) in enumerate(sections, 1):
        body = "\n".join(blocks)
        if "<h1>" not in body:
            body = f"<h1>{html.escape(title)}</h1>\n" + body
        chapters.append(Chapter(id=f"ch{idx:03d}", filename=f"ch{idx:03d}.xhtml", title=title, body_html=body))

    return chapters, images, cover_bytes


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Convert PDF, TXT, Markdown, Word (.docx), PowerPoint (.pptx), or Images into a clean EPUB3."
    )
    parser.add_argument("inputs", nargs="+", help="Input file(s) or folder")
    parser.add_argument("-o", "--output", required=True, help="Output .epub file path")
    parser.add_argument("--title", default="", help="Book title (defaults to input filename)")
    parser.add_argument("--author", default="未知作者", help="Author name")
    parser.add_argument("--description", default="", help="Book description")
    parser.add_argument("--cover", default="", help="Optional custom cover image path")
    parser.add_argument(
        "--style",
        choices=["modern", "novel"],
        default="modern",
        help="Paragraph style: 'modern' (non-fiction spacing) or 'novel' (2em indent)",
    )
    parser.add_argument(
        "--pdf-mode",
        choices=["auto", "text", "ocr", "image"],
        default="auto",
        help="PDF handling mode (auto detects scanned PDFs)",
    )
    parser.add_argument(
        "--image-mode",
        choices=["gallery", "ocr"],
        default="gallery",
        help="Image folder handling mode: 'gallery' (illustrated/manga) or 'ocr' (reflowable text)",
    )
    parser.add_argument(
        "--ocr-engine",
        choices=["auto", "cloud-api", "vision", "rapidocr"],
        default="auto",
        help="OCR backend when local/API OCR is needed (auto: macOS Vision -> RapidOCR)",
    )
    parser.add_argument(
        "--no-scan-figures",
        action="store_true",
        help="Disable automatic illustration cropping on scanned PDF pages",
    )
    args = parser.parse_args()

    first = os.path.abspath(args.inputs[0])
    default_title = os.path.splitext(os.path.basename(first.rstrip("/\\")))[0]
    meta = BookMeta(
        title=args.title or default_title,
        author=args.author,
        description=args.description,
        style=args.style,
    )

    if len(args.inputs) > 1:
        chapters, images, auto_cover = convert_images(args.inputs, meta, image_mode=args.image_mode, ocr_engine=args.ocr_engine)
    elif os.path.isdir(first):
        entries = os.listdir(first)
        if any(e.lower().endswith(".md") for e in entries):
            chapters, images, auto_cover = convert_markdown(first, meta)
        else:
            chapters, images, auto_cover = convert_images([first], meta, image_mode=args.image_mode, ocr_engine=args.ocr_engine)
    else:
        ext = os.path.splitext(first)[1].lower()
        if ext == ".pdf":
            chapters, images, auto_cover = convert_pdf(
                first,
                meta,
                pdf_mode=args.pdf_mode,
                ocr_engine=args.ocr_engine,
                scan_figures=not args.no_scan_figures,
            )
        elif ext == ".txt":
            chapters, images, auto_cover = convert_txt(first, meta)
        elif ext in (".md", ".markdown"):
            chapters, images, auto_cover = convert_markdown(first, meta)
        elif ext == ".docx":
            chapters, images, auto_cover = convert_docx(first, meta)
        elif ext == ".pptx":
            chapters, images, auto_cover = convert_pptx(first, meta)
        elif ext in IMAGE_EXTS:
            chapters, images, auto_cover = convert_images([first], meta, image_mode=args.image_mode, ocr_engine=args.ocr_engine)
        else:
            raise ValueError(f"Unsupported input format: {ext}")

    cover_bytes = None
    if args.cover:
        with open(args.cover, "rb") as f:
            cover_bytes = f.read()
    else:
        cover_bytes = auto_cover

    out_path = build_epub_file(args.output, meta, chapters, images=images, cover_bytes=cover_bytes)
    report = validate_epub(out_path)

    print(f"EPUB created: {out_path}")
    print(f"Title: {meta.title} | Author: {meta.author} | Style: {meta.style}")
    print(f"Chapters: {len(chapters)} | Embedded images: {len(images)} | Size: {report['size_kb']} KB")
    print(f"Validation: {'PASS' if report['valid'] else 'FAIL'} ({report['xml_files_checked']} XML files checked)")
    if report["errors"]:
        for err in report["errors"]:
            print("  ERROR:", err)
        sys.exit(1)


if __name__ == "__main__":
    main()
