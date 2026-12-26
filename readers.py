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
