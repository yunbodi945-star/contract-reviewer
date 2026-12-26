# -*- coding: utf-8 -*-
"""文件读取层：txt / md / docx / pdf → 纯文本。零第三方依赖。

- txt/md：直接读（utf-8-sig，兼容记事本 BOM）；
- docx：docx 本质是 zip 包，正文在 word/document.xml，用标准库 zipfile + XML 解析；
- pdf：基础文本提取（解 FlateDecode 流、取 Tj/TJ 文字串）。
  局限说清：扫描件 PDF（图片）没有文字层，提取不到——需先 OCR 或转成 docx/txt；
  复杂排版 PDF 可能顺序错乱。提取结果太短时明确报错，不硬审。
"""
import os
import re
import zipfile
import zlib
import xml.etree.ElementTree as ET

SUPPORTED = (".txt", ".md", ".docx", ".pdf")


class ReadError(Exception):
    pass


def _read_docx(path):
    try:
        with zipfile.ZipFile(path) as z:
            xml_bytes = z.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError, OSError) as e:
        raise ReadError("docx 文件读不了（可能损坏或不是 Word 文档）：%s" % e)
    root = ET.fromstring(xml_bytes)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paragraphs = []
    for p in root.iter("{%s}p" % ns["w"]):
        texts = []
        for node in p.iter():
            if node.tag == "{%s}t" % ns["w"] and node.text:
                texts.append(node.text)
            elif node.tag == "{%s}tab" % ns["w"]:
                texts.append("\t")
            elif node.tag == "{%s}br" % ns["w"]:
                texts.append("\n")
        line = "".join(texts).strip()
        if line:
            paragraphs.append(line)
    text = "\n\n".join(paragraphs)
    if len(text) < 20:
        raise ReadError("docx 里没提取到足够文字，请确认文档有正文内容。")
    return text


def _pdf_unescape(s):
    s = s.replace(r"\(", "(").replace(r"\)", ")").replace(r"\\", "\\")
    s = re.sub(r"\\[nrt]", " ", s)
    return s


def _read_pdf(path):
    with open(path, "rb") as f:
        data = f.read()
    if not data.startswith(b"%PDF"):
        raise ReadError("这不是有效的 PDF 文件。")
    chunks = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        raw = m.group(1).rstrip(b"\r\n")
        try:
            content = zlib.decompress(raw)
        except zlib.error:
            content = raw
        # 文字串：(....) Tj 与 [(..) -10 (..)] TJ
        for tm in re.finditer(rb"\((?:\\.|[^()\\])*\)\s*(?:Tj|TJ|')", content):
            s = tm.group(0)
            inner = s[1:s.rfind(b")")]
            try:
                chunks.append(_pdf_unescape(inner.decode("utf-8")))
            except UnicodeDecodeError:
                try:
                    chunks.append(inner.decode("gbk"))
                except UnicodeDecodeError:
                    pass
        for hm in re.finditer(rb"<([0-9A-Fa-f\s]+)>\s*Tj", content):
            hexs = re.sub(rb"\s", b"", hm.group(1))
            if len(hexs) % 2:
                hexs += b"0"
            try:
                b = bytes.fromhex(hexs.decode("ascii"))
                chunks.append(b.decode("utf-16-be"))
            except (ValueError, UnicodeDecodeError):
                pass
    text = "\n".join(c.strip() for c in chunks if c.strip())
    if len(text) < 50:
        raise ReadError(
            "PDF 里没提取到足够文字。它可能是扫描件（图片 PDF），"
            "本工具暂不支持 OCR：请先用扫描软件转成可复制文字的 PDF，"
            "或把合同内容存成 .docx / .txt 再审查。")
    return text


def read_contract_file(path):
    """按扩展名读取合同文件，返回纯文本。失败抛 ReadError（人话）。"""
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED:
        raise ReadError("不支持的文件格式 %s，目前支持 txt / md / docx / pdf。" % ext)
    if ext in (".txt", ".md"):
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
        if len(text.strip()) < 20:
            raise ReadError("文件内容太短，不像一份完整合同。")
        return text
    if ext == ".docx":
        return _read_docx(path)
    return _read_pdf(path)


# ---------------- OCR（图片 / 扫描件 / 内嵌图） ----------------
# 引擎：tesseract 命令行（Railway 构建时由 nixpacks.toml 安装
# tesseract-ocr + tesseract-ocr-chi-sim）。本地没装时 ocr_available()=False，
# 上层优雅降级明示，不假装能识别。零第三方 Python 依赖保持。
import shutil
import struct
import subprocess

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
SUPPORTED_ALL = SUPPORTED + IMAGE_EXTS
MAX_OCR_IMAGES = 10


def ocr_available():
    return shutil.which("tesseract") is not None


def _ocr_quality_warning(text):
    """识别质量粗判：有效字符占比太低或太短时提醒人工核对。"""
    t = (text or "").strip()
    if len(t) < 30:
        return "识别出的文字很少，请核对图片是否清晰、完整。"
    good = sum(1 for c in t if c.isalnum() or "\u4e00" <= c <= "\u9fff"
               or c in "，。；：、（）《》%./-年月日元")
    if good / max(len(t), 1) < 0.6:
        return "识别结果可能有较多乱码，请逐条核对后再审查。"
    return ""


def ocr_image_bytes(data):
    """对一张图片字节做 OCR，返回文本。无引擎抛 ReadError 明示。"""
    exe = shutil.which("tesseract")
    if not exe:
        raise ReadError(
            "当前环境未安装 OCR 引擎，图片/扫描件暂时识别不了："
            "请把合同存成 docx/txt，或粘贴文字。线上版部署后自带中文 OCR。")
    try:
        proc = subprocess.run(
            [exe, "stdin", "stdout", "-l", "chi_sim+eng", "--psm", "6"],
            input=data, capture_output=True, timeout=90)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ReadError("图片识别失败：%s" % e)
    text = proc.stdout.decode("utf-8", "replace").strip()
    if proc.returncode != 0 and not text:
        raise ReadError("图片识别失败，图片可能损坏或格式不受支持。")
    return text


def _png_encode(width, height, color_type, raw_rows):
    """极简 PNG 编码（供 PDF FlateDecode 原始像素转 tesseract 可读格式）。"""
    def chunk(tag, payload):
        c = struct.pack(">I", len(payload)) + tag + payload
        return c + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw_rows))
            + chunk(b"IEND", b""))


def _pdf_embedded_images(data):
    """提取 PDF 内嵌图片：DCTDecode 直接是 JPEG；FlateDecode 原始像素转 PNG。
    返回图片字节列表（上限 MAX_OCR_IMAGES）。"""
    images = []
    for m in re.finditer(rb"<<(.*?)>>\s*stream\r?\n(.*?)endstream", data, re.S):
        if len(images) >= MAX_OCR_IMAGES:
            break
        header, raw = m.group(1), m.group(2).rstrip(b"\r\n")
        if b"/Subtype" not in header or b"/Image" not in header:
            continue
        if b"DCTDecode" in header:
            images.append(raw)
            continue
        if b"FlateDecode" not in header:
            continue
        wm = re.search(rb"/Width\s+(\d+)", header)
        hm = re.search(rb"/Height\s+(\d+)", header)
        if not wm or not hm:
            continue
        width, height = int(wm.group(1)), int(hm.group(1))
        if width <= 0 or height <= 0 or width * height > 40_000_000:
            continue
        try:
            pixels = zlib.decompress(raw)
        except zlib.error:
            continue
        if b"DeviceRGB" in header:
            bpp, color_type = 3, 2
        elif b"DeviceGray" in header:
            bpp, color_type = 1, 0
        else:
            continue
        stride = width * bpp
        if len(pixels) < stride * height:
            continue
        rows = b"".join(b"\x00" + pixels[i * stride:(i + 1) * stride]
                        for i in range(height))
        images.append(_png_encode(width, height, color_type, rows))
    return images


def _docx_embedded_images(path):
    images = []
    try:
        with zipfile.ZipFile(path) as z:
            for name in z.namelist():
                if len(images) >= MAX_OCR_IMAGES:
                    break
                if name.startswith("word/media/") and \
                        os.path.splitext(name)[1].lower() in IMAGE_EXTS + (".bmp", ".gif", ".tiff"):
                    images.append(z.read(name))
    except (zipfile.BadZipFile, OSError):
        pass
    return images


def _ocr_images(images):
    """批量 OCR，返回 (合并文本, 成功张数)。单张失败不拖垮整份。"""
    texts, ok = [], 0
    for img in images:
        try:
            t = ocr_image_bytes(img)
        except ReadError:
            continue
        if t.strip():
            texts.append(t.strip())
            ok += 1
    return "\n\n".join(texts), ok


def read_contract_detailed(path):
    """读取合同并返回 (文本, 元信息)。元信息含 ocr_used/ocr_images/
    ocr_warning/source_kind，供网页端如实呈现识别情况。"""
    ext = os.path.splitext(path)[1].lower()
    meta = {"ocr_used": False, "ocr_images": 0, "ocr_warning": "",
            "source_kind": ext.lstrip(".") or "unknown"}
    if ext in IMAGE_EXTS:
        with open(path, "rb") as f:
            data = f.read()
        text = ocr_image_bytes(data)
        meta.update(ocr_used=True, ocr_images=1,
                    ocr_warning=_ocr_quality_warning(text))
        if len(text.strip()) < 20:
            raise ReadError("图片里没识别出足够文字，请换一张更清晰、"
                            "完整的合同照片。")
        return text, meta
    if ext == ".docx":
        images = _docx_embedded_images(path)
        try:
            text = _read_docx(path)
        except ReadError:
            text = ""
        if images:
            if ocr_available():
                ocr_text, ok = _ocr_images(images)
                if ocr_text:
                    meta.update(ocr_used=True, ocr_images=ok,
                                ocr_warning=_ocr_quality_warning(ocr_text))
                    text = (text + "\n\n【文档内图片识别文字】\n" + ocr_text).strip()
            elif not text:
                raise ReadError("docx 正文为空且含图片，当前环境无 OCR 引擎识别不了内嵌图片。")
            else:
                meta["ocr_warning"] = ("文档含 %d 张内嵌图片，当前环境无 OCR "
                                       "引擎，未识别图片内容。" % len(images))
        if len(text.strip()) < 20:
            raise ReadError("docx 里没提取到足够文字，请确认文档有正文内容。")
        return text, meta
    if ext == ".pdf":
        with open(path, "rb") as f:
            data = f.read()
        if not data.startswith(b"%PDF"):
            raise ReadError("这不是有效的 PDF 文件。")
        try:
            return _read_pdf(path), meta
        except ReadError:
            images = _pdf_embedded_images(data)
            if not images:
                raise
            if not ocr_available():
                raise ReadError(
                    "这是扫描件 PDF（共 %d 页图片），当前环境未安装 OCR 引擎："
                    "线上版自带中文 OCR，或先把合同存成 docx/txt。" % len(images))
            text, ok = _ocr_images(images)
            if len(text.strip()) < 20:
                raise ReadError("扫描件识别出的文字太少，请确认扫描清晰完整。")
            meta.update(ocr_used=True, ocr_images=ok,
                        ocr_warning=_ocr_quality_warning(text))
            return text, meta
    if ext in (".txt", ".md"):
        return read_contract_file(path), meta
    raise ReadError("不支持的文件格式 %s，目前支持 txt / md / docx / pdf / "
                    "png / jpg / jpeg / webp。" % ext)
