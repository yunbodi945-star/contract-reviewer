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

# 解压炸弹 / 资源上限（最终审查 M6）：任何单文件解析都有硬顶，
# 超限明确报错，不把内存/CPU 交给恶意构造文件。
MAX_TEXT_BYTES = 5 * 1024 * 1024        # txt/md 原始字节上限
MAX_DOCX_ENTRIES = 2000                 # zip 条目数上限
MAX_DOCX_UNCOMPRESSED = 50 * 1024 * 1024  # zip 解压后总大小上限
MAX_DOCX_XML = 20 * 1024 * 1024         # document.xml 上限
MAX_EMBEDDED_IMAGE = 10 * 1024 * 1024   # 单张内嵌图上限
MAX_EMBEDDED_TOTAL = 30 * 1024 * 1024   # 内嵌图总大小上限
MAX_PDF_BYTES = 20 * 1024 * 1024
MAX_PDF_STREAMS = 300
MAX_PDF_STREAM_DECOMPRESSED = 10 * 1024 * 1024
MAX_PDF_TOTAL_DECOMPRESSED = 30 * 1024 * 1024
MAX_EXTRACTED_CHARS = 500_000
MAX_IMAGE_PIXELS = 25_000_000           # 图片像素上限（防像素炸弹）
OCR_TOTAL_DEADLINE = 180                # 批量 OCR 总时限（秒）

_XML_ILLEGAL_RE = re.compile(
    "[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffe\uffff]")


def strip_xml_illegal(text):
    return _XML_ILLEGAL_RE.sub("", text or "")


def _read_limited(fileobj, limit, what):
    """限长读取：超过 limit 立即报错，不全量载入。"""
    data = fileobj.read(limit + 1)
    if len(data) > limit:
        raise ReadError("%s过大（上限 %dMB），请拆分或压缩后再试。"
                        % (what, limit // 1048576))
    return data


class ReadError(Exception):
    pass


def _read_docx(path):
    try:
        with zipfile.ZipFile(path) as z:
            infos = z.infolist()
            if len(infos) > MAX_DOCX_ENTRIES:
                raise ReadError("docx 内部文件过多，疑似异常文件，已拒绝解析。")
            total = sum(i.file_size for i in infos)
            if total > MAX_DOCX_UNCOMPRESSED:
                raise ReadError("docx 解压后过大（上限 %dMB），"
                                "疑似解压炸弹，已拒绝解析。"
                                % (MAX_DOCX_UNCOMPRESSED // 1048576))
            try:
                info = z.getinfo("word/document.xml")
            except KeyError:
                raise ReadError("docx 里没有正文（word/document.xml），"
                                "可能不是 Word 文档或文件已损坏。")
            if info.file_size > MAX_DOCX_XML:
                raise ReadError("docx 正文过大（上限 %dMB），已拒绝解析。"
                                % (MAX_DOCX_XML // 1048576))
            with z.open(info) as f:
                xml_bytes = _read_limited(f, MAX_DOCX_XML, "docx 正文")
    except ReadError:
        raise
    except (zipfile.BadZipFile, OSError, RuntimeError):
        raise ReadError("docx 文件读不了：可能已损坏、被加密，"
                        "或不是 Word 文档。请用 Word/WPS 打开确认后另存再试。")
    if b"<!DOCTYPE" in xml_bytes[:4096] or b"<!ENTITY" in xml_bytes[:8192]:
        raise ReadError("docx 正文含异常的 XML 实体声明，已拒绝解析。")
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        raise ReadError("docx 正文 XML 损坏，解析不了："
                        "请用 Word/WPS 打开确认后另存为新文件再试。")
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paragraphs = []
    total_chars = 0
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
            total_chars += len(line)
            if total_chars > MAX_EXTRACTED_CHARS:
                raise ReadError("docx 提取文字过长（上限 %d 字），请拆分后再审。"
                                % MAX_EXTRACTED_CHARS)
    text = strip_xml_illegal("\n\n".join(paragraphs))
    if len(text) < 20:
        raise ReadError("docx 里没提取到足够文字，请确认文档有正文内容。")
    return text


def _pdf_unescape(s):
    s = s.replace(r"\(", "(").replace(r"\)", ")").replace(r"\\", "\\")
    s = re.sub(r"\\[nrt]", " ", s)
    return s


def _decompress_limited(raw, limit):
    """限长解压：超过 limit 截断并标记，不全量展开（防流炸弹）。"""
    decomp = zlib.decompressobj()
    out = decomp.decompress(raw, limit + 1)
    return out, len(out) > limit


def _read_pdf(path):
    with open(path, "rb") as f:
        data = _read_limited(f, MAX_PDF_BYTES, "PDF 文件")
    if not data.startswith(b"%PDF"):
        raise ReadError("这不是有效的 PDF 文件。")
    chunks = []
    total_decompressed = 0
    stream_count = 0
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        stream_count += 1
        if stream_count > MAX_PDF_STREAMS:
            raise ReadError("PDF 内部数据流过多，疑似异常文件，已拒绝解析。")
        raw = m.group(1).rstrip(b"\r\n")
        try:
            content, over = _decompress_limited(
                raw, MAX_PDF_STREAM_DECOMPRESSED)
            if over:
                continue  # 单流解压超限：跳过该流，不展开
        except zlib.error:
            content = raw
        total_decompressed += len(content)
        if total_decompressed > MAX_PDF_TOTAL_DECOMPRESSED:
            raise ReadError("PDF 解压后数据过大，疑似解压炸弹，已拒绝解析。")
        # 文字串：(....) Tj 与 [(..) -10 (..)] TJ
        for tm in re.finditer(rb"\((?:\\.|[^()\\])*\)\s*(?:Tj|TJ|')", content):
            s_ = tm.group(0)
            inner = s_[1:s_.rfind(b")")]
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
        if sum(len(c) for c in chunks) > MAX_EXTRACTED_CHARS:
            raise ReadError("PDF 提取文字过长（上限 %d 字），请拆分后再审。"
                            % MAX_EXTRACTED_CHARS)
    text = strip_xml_illegal("\n".join(c.strip() for c in chunks if c.strip()))
    if len(text) < 50:
        raise ReadError(
            "PDF 里没提取到足够文字。它可能是扫描件（图片 PDF），"
            "网页版可对扫描件做 OCR 识别；命令行版请先转成可复制文字的 PDF，"
            "或把合同内容存成 .docx / .txt 再审查。")
    return text


def read_contract_file(path):
    """按扩展名读取合同文件，返回纯文本。失败抛 ReadError（人话）。"""
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED:
        raise ReadError("不支持的文件格式 %s，目前支持 txt / md / docx / pdf。" % ext)
    if ext in (".txt", ".md"):
        with open(path, "rb") as f:
            raw = _read_limited(f, MAX_TEXT_BYTES, "文本文件")
        text = None
        for enc in ("utf-8-sig", "gb18030"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise ReadError("文本文件编码识别不了（不是 UTF-8/GBK），"
                            "请另存为 UTF-8 后再试，或直接粘贴合同文字。")
        text = strip_xml_illegal(text)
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
import time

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


def image_pixels(data):
    """从文件头嗅探图片像素数（PNG/JPEG/WebP/GIF/BMP），识别不了返回 None。"""
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
            w, h = struct.unpack(">II", data[16:24])
            return w * h
        if data[:6] in (b"GIF87a", b"GIF89a") and len(data) >= 10:
            w, h = struct.unpack("<HH", data[6:10])
            return w * h
        if data[:2] == b"BM" and len(data) >= 26:
            w, h = struct.unpack("<ii", data[18:26])
            return abs(w * h)
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            if data[12:16] == b"VP8X" and len(data) >= 30:
                w = int.from_bytes(data[24:27], "little") + 1
                h = int.from_bytes(data[27:30], "little") + 1
                return w * h
            return None
        if data[:2] == b"\xff\xd8":  # JPEG：扫 SOF 标记
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xC0, 0xC1, 0xC2):
                    h, w = struct.unpack(">HH", data[i + 5:i + 9])
                    return w * h
                if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                seg = struct.unpack(">H", data[i + 2:i + 4])[0]
                i += 2 + seg
    except (struct.error, IndexError):
        return None
    return None


def ocr_image_bytes(data, timeout=90):
    """对一张图片字节做 OCR，返回文本。无引擎抛 ReadError 明示。
    像素超限（像素炸弹）在调用引擎前拒绝。"""
    if len(data) > MAX_EMBEDDED_IMAGE:
        raise ReadError("图片过大（上限 %dMB），请压缩后再上传。"
                        % (MAX_EMBEDDED_IMAGE // 1048576))
    pixels = image_pixels(data)
    if pixels is not None and pixels > MAX_IMAGE_PIXELS:
        raise ReadError("图片像素过高（上限 %d 万像素），请缩小后再上传。"
                        % (MAX_IMAGE_PIXELS // 10000))
    exe = shutil.which("tesseract")
    if not exe:
        raise ReadError(
            "当前环境未安装 OCR 引擎，图片/扫描件暂时识别不了："
            "请把合同存成 docx/txt，或粘贴文字。线上版部署后自带中文 OCR。")
    try:
        proc = subprocess.run(
            [exe, "stdin", "stdout", "-l", "chi_sim+eng", "--psm", "6"],
            input=data, capture_output=True, timeout=max(1, timeout))
    except subprocess.TimeoutExpired:
        raise ReadError("图片识别超时，请换一张更清晰、页数更少的图片。")
    except OSError:
        raise ReadError("图片识别失败，请换一张图片或粘贴文字。")
    text = strip_xml_illegal(proc.stdout.decode("utf-8", "replace").strip())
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
            if len(raw) <= MAX_EMBEDDED_IMAGE:
                images.append(raw)
            continue
        if b"FlateDecode" not in header:
            continue
        wm = re.search(rb"/Width\s+(\d+)", header)
        hm = re.search(rb"/Height\s+(\d+)", header)
        if not wm or not hm:
            continue
        width, height = int(wm.group(1)), int(hm.group(1))
        if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
            continue
        try:
            pixels, over = _decompress_limited(
                raw, MAX_IMAGE_PIXELS * 4)
            if over:
                continue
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
    total = 0
    try:
        with zipfile.ZipFile(path) as z:
            if len(z.infolist()) > MAX_DOCX_ENTRIES:
                return []
            for info in z.infolist():
                if len(images) >= MAX_OCR_IMAGES:
                    break
                name = info.filename
                if not (name.startswith("word/media/")
                        and os.path.splitext(name)[1].lower()
                        in IMAGE_EXTS + (".bmp", ".gif", ".tiff")):
                    continue
                # 先看解压后声明大小，超限不读（防内嵌图炸弹）
                if info.file_size > MAX_EMBEDDED_IMAGE:
                    continue
                if total + info.file_size > MAX_EMBEDDED_TOTAL:
                    break
                with z.open(info) as f:
                    data = f.read(MAX_EMBEDDED_IMAGE + 1)
                if len(data) > MAX_EMBEDDED_IMAGE:
                    continue
                total += len(data)
                images.append(data)
    except (zipfile.BadZipFile, OSError, RuntimeError):
        pass
    return images


def _ocr_images(images):
    """批量 OCR，返回 (合并文本, 成功张数)。单张失败不拖垮整份；
    总时限 OCR_TOTAL_DEADLINE 秒，超时停止后续图片。"""
    texts, ok = [], 0
    deadline = time.monotonic() + OCR_TOTAL_DEADLINE
    for img in images:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            t = ocr_image_bytes(img, timeout=min(90, remaining))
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
            data = _read_limited(f, MAX_EMBEDDED_IMAGE, "图片文件")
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
            data = _read_limited(f, MAX_PDF_BYTES, "PDF 文件")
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
