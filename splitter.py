# -*- coding: utf-8 -*-
"""条款切分层：把合同纯文本切成一条条条款。

切分策略（从强到弱，命中哪档用哪档）：
1. 「第X条」标题（中文数字或阿拉伯数字）——国内合同最常见格式；
2. 「一、」「二、」中文序号标题；
3. 「1.」「1、」阿拉伯数字序号标题（要求行首且序号递增感，防误切正文里的数字）；
4. 都没有就按空行分段，每段算一条。

标题之前的文字（合同名称、甲乙方信息、鉴于条款等）单独作为「首部」返回，
不参与逐条审查，但会参与缺失条款检查（主体信息常在首部）。
只用标准库 re。
"""
import re

# 第X条：X 可以是中文数字（一二三…十百）或阿拉伯数字
_RE_ARTICLE = re.compile(
    r"(?m)^[ \t　]*(第[一二三四五六七八九十百零〇\d]+条)[ \t　]*([^\n]*)"
)
# 一、标题
_RE_CN_NUM = re.compile(r"(?m)^[ \t　]*([一二三四五六七八九十]+、)[ \t　]*([^\n]*)")
# 1. / 1、 标题（限制 1-2 位数字，避免把年份/金额行误切）
_RE_AR_NUM = re.compile(r"(?m)^[ \t　]*(\d{1,2}[.、])[ \t　]*([^\n]*)")


def _split_by_matches(text, matches):
    """按标题匹配位置切分，返回 (首部, [条款 dict])。"""
    head = text[: matches[0].start()].strip()
    clauses = []
    for i, m in enumerate(matches):
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        label = m.group(1).strip()
        title = (m.group(2) or "").strip()
        # 标题行可能就是整条内容（如「第一条 甲方应在三日内付款。」），
        # title 过长时不算标题，避免报告里出现一整句当标题
        if len(title) > 30:
            title = ""
        clauses.append(
            {
                "index": i + 1,
                "label": label,
                "title": title,
                "text": body,
            }
        )
    return head, clauses


def split_contract(text):
    """切分合同文本，返回 {"head": 首部, "clauses": [条款...], "method": 切分方式}。

    条款 dict: index（序号，从 1 起）/ label（第X条等）/ title（标题，可空）/ text（原文）。
    """
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return {"head": "", "clauses": [], "method": "empty"}

    for method, pattern in (
        ("article", _RE_ARTICLE),
        ("cn_num", _RE_CN_NUM),
        ("ar_num", _RE_AR_NUM),
    ):
        matches = list(pattern.finditer(text))
        # 至少切出 2 条才算这种格式成立，1 条多半是正文里偶然出现
        if len(matches) >= 2:
            head, clauses = _split_by_matches(text, matches)
            return {"head": head, "clauses": clauses, "method": method}

    # 兜底：按空行分段
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paragraphs:
        paragraphs = [text]
    clauses = [
        {"index": i + 1, "label": "段落%d" % (i + 1), "title": "", "text": p}
        for i, p in enumerate(paragraphs)
    ]
    return {"head": "", "clauses": clauses, "method": "paragraph"}
