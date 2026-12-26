# -*- coding: utf-8 -*-
"""报告导出层：Markdown 之外，再导出 Word(.docx) 和可打印 HTML。

为什么这样选（零第三方依赖约束下）：
- docx 是 zip + XML，标准库就能生成，Word/WPS 都能打开、能批注能改——
  这是律所/法务真实工作流吃的格式；
- PDF 直接生成需要嵌入中文字体，零依赖做不好；改为导出排版好的 HTML，
  浏览器打开 Ctrl+P 另存为 PDF 即可，效果等同。
"""
import html
import os
import zipfile
from xml.sax.saxutils import escape as xml_escape

import prompt as prompt_mod
import readers
import rectifier
import reviewer

# 等级色按 WCAG AA（白底小字 ≥4.5:1）加深
_LEVEL_COLOR = {"高": "B03A2E", "中": "A04000", "低": "7D6608",
                "无明显风险": "1E8449"}


def _esc(value):
    """HTML 全字段转义（等级/标签/类别/立场等同样不信任）。"""
    return html.escape(str(value if value is not None else ""), quote=True)


def _sorted_results(review):
    order = {"高": 0, "中": 1, "低": 2, "无明显风险": 3}
    return sorted(review["results"], key=lambda x: (order[x["level"]], x["index"]))


def _counts(review):
    counts = {lv: 0 for lv in prompt_mod.LEVELS}
    for r in review["results"]:
        counts[r["level"]] += 1
    return counts


# ---------------- HTML（打印另存 PDF） ----------------

def render_html(review, source_name="合同"):
    counts = _counts(review)
    rows = []
    for r in _sorted_results(review):
        rows.append(
            '<tr><td style="color:#%s;font-weight:bold">%s</td><td>%s%s</td>'
            "<td>%s</td><td>%s</td></tr>" % (
                _LEVEL_COLOR.get(r["level"], "333333"), _esc(r["level"]),
                _esc(r["label"]),
                (" " + _esc(r["title"])) if r.get("title") else "",
                _esc(r["category"]), _esc(r["problem"][:80])))
    missing = "".join(
        "<li><b>%s</b>（%s）：%s</li>" % (
            _esc(m["category"]), _esc(m.get("tier", "建议约定")),
            _esc(m["hint"]))
        for m in review["missing"]) or "<li>常用条款类别均有提及。</li>"

    details = []
    for r in _sorted_results(review):
        revised = ""
        if r.get("revised"):
            revised = ('<p><b>建议改后条款（可直接替换）：</b></p>'
                       '<blockquote class="revised">%s</blockquote>'
                       % _esc(r["revised"]).replace("\n", "<br>"))
        details.append(
            '<div class="clause"><h3 style="color:#%s">[%s] %s%s · %s</h3>'
            "<blockquote>%s</blockquote>"
            "<p><b>问题说明：</b>%s</p>%s%s</div>" % (
                _LEVEL_COLOR.get(r["level"], "333333"), _esc(r["level"]),
                _esc(r["label"]),
                (" " + _esc(r["title"])) if r.get("title") else "",
                _esc(r["category"]),
                _esc(r["text"]).replace("\n", "<br>"),
                _esc(r["problem"]),
                ("<p><b>修改建议：</b>%s</p>" % _esc(r["suggestion"]))
                if r["suggestion"] else "",
                revised))

    return """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>合同风险审查报告 · %s</title>
<style>
body{font-family:"Microsoft YaHei","PingFang SC",sans-serif;max-width:860px;
margin:24px auto;padding:0 20px;color:#222;line-height:1.7}
h1{font-size:22px} h2{font-size:17px;border-bottom:2px solid #333;padding-bottom:4px}
h3{font-size:15px;margin:18px 0 6px}
table{border-collapse:collapse;width:100%%;font-size:13px}
td,th{border:1px solid #ccc;padding:6px 8px;text-align:left;vertical-align:top}
blockquote{background:#f6f6f6;border-left:4px solid #bbb;margin:8px 0;
padding:8px 12px;white-space:pre-wrap}
blockquote.revised{background:#eef7ee;border-left-color:#229954}
.clause{page-break-inside:avoid}
.disclaimer{color:#595959;font-size:13px;border-top:1px solid #ccc;margin-top:28px;padding-top:10px}
@media print{body{margin:0}}
</style></head><body>
<h1>合同风险审查报告 · %s</h1>
<p>审查立场：%s · 合同类型：%s · 共审查 %d 条：高风险 %d / 中风险 %d / 低风险 %d / 无明显风险 %d。</p>
<h2>风险清单</h2>
<table><tr><th>等级</th><th>条款</th><th>类别</th><th>问题摘要</th></tr>%s</table>
<h2>缺失条款提示（规则检查）</h2><ul>%s</ul>
<h2>逐条审查明细</h2>%s
<p class="disclaimer">%s</p>
</body></html>""" % (
        _esc(source_name), _esc(source_name),
        _esc(review.get("stance", "中立")),
        _esc(review.get("contract_type", "通用")),
        len(review["results"]), counts["高"], counts["中"], counts["低"],
        counts["无明显风险"], "".join(rows), missing, "".join(details),
        _esc(reviewer.DISCLAIMER))


# ---------------- Word (.docx) ----------------

def _p(text, bold=False, size=21, color=None, space_after=120):
    """一个段落。size 单位为半磅（21=10.5pt）。"""
    rpr = "<w:rPr>%s<w:sz w:val=\"%d\"/>%s</w:rPr>" % (
        "<w:b/>" if bold else "", size,
        '<w:color w:val="%s"/>' % color if color else "")
    return ('<w:p><w:pPr><w:spacing w:after="%d"/></w:pPr>'
            "<w:r>%s<w:t xml:space=\"preserve\">%s</w:t></w:r></w:p>"
            % (space_after, rpr,
               xml_escape(readers.strip_xml_illegal(str(text)))))


def _table(headers, rows):
    def cell(text, bold=False, color=None):
        return ("<w:tc><w:tcPr><w:tcBorders>"
                "<w:top w:val=\"single\" w:sz=\"4\"/>"
                "<w:left w:val=\"single\" w:sz=\"4\"/>"
                "<w:bottom w:val=\"single\" w:sz=\"4\"/>"
                "<w:right w:val=\"single\" w:sz=\"4\"/></w:tcBorders></w:tcPr>"
                + _p(text, bold=bold, size=19, color=color, space_after=40)
                + "</w:tc>")
    trs = ["<w:tr>%s</w:tr>" % "".join(cell(h, bold=True) for h in headers)]
    for row in rows:
        trs.append("<w:tr>%s</w:tr>" % "".join(
            cell(str(c), color=_LEVEL_COLOR.get(c) if i == 0 else None)
            for i, c in enumerate(row)))
    return "<w:tbl>%s</w:tbl>" % "".join(trs)


def write_docx(review, source_name, out_path):
    counts = _counts(review)
    body = [
        _p("合同风险审查报告 · %s" % source_name, bold=True, size=36, space_after=200),
        _p("审查立场：%s · 合同类型：%s · 共审查 %d 条：高风险 %d / 中风险 %d / "
           "低风险 %d / 无明显风险 %d。" % (
               review.get("stance", "中立"), review.get("contract_type", "通用"),
               len(review["results"]), counts["高"], counts["中"], counts["低"],
               counts["无明显风险"])),
        _p("风险清单", bold=True, size=28, space_after=100),
        _table(["等级", "条款", "类别", "问题摘要"],
               [[r["level"], r["label"] + ((" " + r["title"]) if r.get("title") else ""),
                 r["category"], r["problem"][:80]]
                for r in _sorted_results(review)]),
        _p("缺失条款提示（规则检查）", bold=True, size=28, space_after=100),
    ]
    if review["missing"]:
        for m in review["missing"]:
            body.append(_p("· %s（%s）：%s" % (
                m["category"], m.get("tier", "建议约定"), m["hint"])))
    else:
        body.append(_p("常用条款类别均有提及（写得好不好见逐条审查）。"))
    body.append(_p("逐条审查明细", bold=True, size=28, space_after=100))
    for r in _sorted_results(review):
        body.append(_p("[%s] %s%s · %s" % (
            r["level"], r["label"], (" " + r["title"]) if r.get("title") else "",
            r["category"]), bold=True, size=24, color=_LEVEL_COLOR[r["level"]]))
        body.append(_p("原文：" + r["text"].replace("\n", " ")))
        body.append(_p("问题说明：" + (r["problem"] or "（无）")))
        if r["suggestion"]:
            body.append(_p("修改建议：" + r["suggestion"]))
        if r.get("revised"):
            body.append(_p("建议改后条款（可直接替换）：" + r["revised"]))
    body.append(_p(reviewer.DISCLAIMER, size=19, color="666666", space_after=0))

    _write_package("".join(body), out_path)
    return out_path


def _write_package(body_xml, out_path, tracked=False):
    """把 document body 打包成 docx。tracked=True 时写入修订设置。"""
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/'
        'wordprocessingml/2006/main"><w:body>%s</w:body></w:document>'
        % body_xml)
    settings_override = (
        '<Override PartName="/word/settings.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
        if tracked else "")
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-'
        'package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        + settings_override + '</Types>')
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
        'relationships"><Relationship Id="rId1" Type="http://schemas.'
        'openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/></Relationships>')
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", document)
        if tracked:
            z.writestr("word/settings.xml",
                       '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                       '<w:settings xmlns:w="http://schemas.openxmlformats.org/'
                       'wordprocessingml/2006/main"><w:trackRevisions/>'
                       '<w:rsid w:val="00A00001"/></w:settings>')
    return out_path


# ---------------- 整改版合同导出（清洁版 / 修订痕迹版） ----------------

def _paras(text):
    return [_p(line) for line in (text or "").split("\n") if line.strip()]


def _ins_para(text, rev_id, date="2026-12-26T00:00:00Z"):
    """真修订标记：整段插入 w:ins（Word/WPS 可接受/拒绝修订）。"""
    runs = []
    for line in (text or "").split("\n"):
        if not line.strip():
            continue
        runs.append(
            '<w:p><w:ins w:id="%d" w:author="合同整改助手" w:date="%s">'
            '<w:r><w:t xml:space="preserve">%s</w:t></w:r></w:ins></w:p>'
            % (rev_id, date,
               xml_escape(readers.strip_xml_illegal(line))))
        rev_id += 1
    return runs, rev_id


def _del_para(text, rev_id, date="2026-12-26T00:00:00Z"):
    """真修订标记：整段删除 w:del + w:delText。"""
    runs = []
    for line in (text or "").split("\n"):
        if not line.strip():
            continue
        runs.append(
            '<w:p><w:del w:id="%d" w:author="合同整改助手" w:date="%s">'
            '<w:r><w:delText xml:space="preserve">%s</w:delText></w:r>'
            '</w:del></w:p>' % (rev_id, date,
                                xml_escape(readers.strip_xml_illegal(line))))
        rev_id += 1
    return runs, rev_id


def write_contract_docx(version, out_path, tracked=False):
    """导出整改版合同 docx。

    tracked=False 清洁版整改建议稿（占位符/未决定拦截由调用方先做，
    签署前须人工复核，不构成可直接签署的承诺）；
    tracked=True 修订痕迹版：改动条原文 w:del、改后 w:ins，
    新增条整段 w:ins，未改条正常显示。Word/WPS 打开可见修订，
    可逐条接受/拒绝。
    """
    body = []
    if version.get("head"):
        body += _paras(version["head"])
    rev_id = 1
    for c in version["clauses"]:
        if not tracked:
            body += _paras(rectifier.clean_clause_text(c["current"]))
        elif c["status"] == "added" or not c["original"]:
            runs, rev_id = _ins_para(c["current"], rev_id)
            body += runs
        elif c["current"] != c["original"]:
            runs, rev_id = _del_para(c["original"], rev_id)
            body += runs
            runs, rev_id = _ins_para(c["current"], rev_id)
            body += runs
        else:
            body += _paras(c["current"])
    if version.get("tail"):
        if tracked:
            runs, rev_id = _ins_para(version["tail"], rev_id)
            body += runs
        else:
            body += _paras(version["tail"])
    _write_package("".join(body), out_path, tracked=tracked)
    return out_path
