# -*- coding: utf-8 -*-
"""审查层：分批调用大模型逐条审查 → 解析结构化结果 → 生成 Markdown 报告。

为什么分批（默认每批 4 条）而不是一条一调用或整份一调用：
- 一条一调用：10 条合同 = 10 次调用，慢且贵；
- 整份一调用：长合同容易超上下文、输出被截断、漏条；
- 分批是折中，批大小可用 REVIEW_BATCH_SIZE 调。
"""
import json
import os
import re

import case_library
import legal_library
import checklist
import prompt as prompt_mod
import rectifier
import splitter

BATCH_SIZE = int(os.environ.get("REVIEW_BATCH_SIZE", "4"))
MAX_CLAUSES = 200          # 单份合同条款数上限（防额度滥用）
MAX_CLAUSE_CHARS = 30_000  # 单条条款字符上限
MAX_CALLS_PER_REVIEW = 60  # 单次审查模型调用上限（含解析重试）

DISCLAIMER = (
    "免责声明：本报告由 AI 生成，风险库/法条/案例由 agent 审校、"
    "非执业律师审校，仅供签约前初筛参考，不构成法律意见，"
    "不能替代执业律师的审查。重大合同请咨询律师后再签署。"
)


class ReviewError(Exception):
    pass


def parse_results(raw_text, expected_indexes):
    """把模型输出解析成 {index: 结果dict}，并校验完整性。

    容错：模型偶尔会带 Markdown 代码块标记或前后废话，先剥掉再找 JSON 对象。
    校验：每条预期条款都必须有结果，等级/类别不在枚举内则归一化兜底。
    """
    text = (raw_text or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ReviewError("模型输出里找不到 JSON 对象")
    try:
        data = json.loads(text[start:end + 1])
    except ValueError as e:
        raise ReviewError("模型输出 JSON 解析失败：%s" % e)
    items = data.get("results")
    if not isinstance(items, list):
        raise ReviewError("模型输出缺少 results 列表")

    results = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            idx = int(item.get("index"))
        except (TypeError, ValueError):
            continue
        level = str(item.get("level", "")).strip()
        if level not in prompt_mod.LEVELS:
            level = "低"  # 枚举外等级兜底为低并在问题说明里保留原文信息
        category = str(item.get("category", "")).strip()
        if category not in prompt_mod.CATEGORIES:
            category = "其他"
        results[idx] = {
            "index": idx,
            "level": level,
            "category": category,
            "problem": str(item.get("problem", "")).strip(),
            "suggestion": str(item.get("suggestion", "")).strip(),
            "revised": str(item.get("revised", "")).strip(),
        }
    missing = [i for i in expected_indexes if i not in results]
    if missing:
        raise ReviewError("模型漏审了条款：%s" % missing)
    return results


def review_contract(text, chat_fn, stance="中立", contract_type="通用"):
    """审查整份合同。chat_fn(messages) -> (文本, usage)，可注入 mock。

    返回 {"head", "clauses", "method", "missing", "results", "usage"}，
    results 为与 clauses 对齐的列表（每项含条款信息 + 审查结论）。
    """
    split = splitter.split_contract(text)
    clauses = split["clauses"]
    if not clauses:
        raise ReviewError("合同文本为空，切不出条款")
    if len(clauses) > MAX_CLAUSES:
        raise ReviewError("合同条款过多（%d 条，上限 %d 条），"
                          "请拆分后分段审查。" % (len(clauses), MAX_CLAUSES))
    for c in clauses:
        if len(c["text"]) > MAX_CLAUSE_CHARS:
            raise ReviewError("%s 过长（上限 %d 字），请拆分该条后再审。"
                              % (c["label"], MAX_CLAUSE_CHARS))
    call_count = [0]

    def counted_chat(messages):
        call_count[0] += 1
        if call_count[0] > MAX_CALLS_PER_REVIEW:
            raise ReviewError("单次审查模型调用已达上限（%d 次），"
                              "请拆分合同后重试。" % MAX_CALLS_PER_REVIEW)
        return chat_fn(messages)
    missing = checklist.check_missing_typed(text, contract_type)

    all_results = {}
    total_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    for i in range(0, len(clauses), BATCH_SIZE):
        batch = clauses[i:i + BATCH_SIZE]
        messages = [
            {"role": "system", "content": prompt_mod.build_system_prompt(stance, contract_type)},
            {"role": "user", "content": prompt_mod.build_user_prompt(batch)},
        ]
        expected = [c["index"] for c in batch]
        raw = ""
        # 解析失败重试 1 次（把错误告诉模型让它重出），再失败就整批报错
        try:
            raw, usage = counted_chat(messages)
            batch_results = parse_results(raw, expected)
        except ReviewError as first_err:
            retry_messages = messages + [
                {"role": "assistant", "content": raw},
                {"role": "user", "content":
                    "上次输出无法解析（%s）。请严格按要求只输出 JSON 对象，"
                    "且每条条款都要有结果。" % first_err},
            ]
            raw, usage = counted_chat(retry_messages)
            batch_results = parse_results(raw, expected)
        all_results.update(batch_results)
        for k in total_usage:
            total_usage[k] += int((usage or {}).get(k, 0) or 0)

    merged = []
    citation_intercepts = []
    for c in clauses:
        item = dict(c)
        item.update(all_results[c["index"]])
        # 法条编号/案号输出拦截：模型自创引用替换为标记并记录
        for field in ("problem", "suggestion", "revised"):
            cleaned, found = rectifier.strip_legal_citations(
                item.get(field, ""))
            if found:
                item[field] = cleaned
                citation_intercepts.append(
                    {"index": c["index"], "label": c["label"],
                     "field": field, "citations": found})
        merged.append(item)
    return {
        "stance": stance,
        "contract_type": contract_type,
        "head": split["head"],
        "method": split["method"],
        "clauses": clauses,
        "missing": missing,
        "results": merged,
        "usage": total_usage,
        "citation_intercepts": citation_intercepts,
        "llm_calls": call_count[0],
    }


_LEVEL_ICON = {"高": "🔴", "中": "🟠", "低": "🟡", "无明显风险": "🟢"}


def render_report(review, source_name="合同"):
    """把审查结果渲染成 Markdown 报告。"""
    results = review["results"]
    counts = {lv: 0 for lv in prompt_mod.LEVELS}
    for r in results:
        counts[r["level"]] += 1

    lines = [
        "# 合同风险审查报告 · %s" % source_name,
        "",
        "审查立场：%s · 合同类型：%s" % (
            review.get("stance", "中立"), review.get("contract_type", "通用")),
        "",
        "共审查 %d 条条款：🔴 高风险 %d 条 · 🟠 中风险 %d 条 · "
        "🟡 低风险 %d 条 · 🟢 无明显风险 %d 条。"
        % (len(results), counts["高"], counts["中"], counts["低"], counts["无明显风险"]),
        "",
    ]
    lines.append(rectifier.one_page_summary(review))
    unsupported = rectifier.validate_numbers(review)
    if unsupported:
        lines.append("## ⚠️ 无依据数字拦截（程序校验）")
        lines.append("")
        lines.append("以下数字在合同原文与风险库中找不到依据，已标记拦截，"
                     "请勿直接采信（防模型编造数字）：")
        for u in unsupported:
            _field_name = {"problem": "问题说明", "suggestion": "修改建议",
                           "revised": "改后条款"}.get(u["field"], u["field"])
            lines.append("- %s 的%s中出现「%s」，无依据"
                         % (u["label"], _field_name, u["claim"]))
        lines.append("")
    lines += [
        "## 风险清单",
        "",
        "| 等级 | 条款 | 类别 | 问题摘要 |",
        "|---|---|---|---|",
    ]
    _order = {"高": 0, "中": 1, "低": 2, "无明显风险": 3}
    for r in sorted(results, key=lambda x: (_order[x["level"]], x["index"])):
        summary = r["problem"].replace("|", "／").replace("\n", " ")[:60]
        lines.append("| %s %s | %s%s | %s | %s |" % (
            _LEVEL_ICON[r["level"]], r["level"], r["label"],
            (" " + r["title"]) if r.get("title") else "",
            r["category"], summary))
    lines.append("")

    if review.get("citation_intercepts"):
        lines.append("## ⚠️ 法条编号/案号拦截（程序校验）")
        lines.append("")
        lines.append("模型输出中自创的法条编号/案号已替换为拦截标记，"
                     "法条依据只以已核实法条库为准：")
        for ci in review["citation_intercepts"]:
            lines.append("- %s：%s" % (ci["label"],
                                       "、".join(ci["citations"])))
        lines.append("")
    anomalies = rectifier.detect_text_anomalies(review)
    if anomalies:
        lines.append("## ⚠️ 主体错字标记（未自动修正）")
        lines.append("")
        for a in anomalies:
            lines.append("- %s「%s」%s，请人工核对义务主体"
                         % (a["label"], a["term"], a["note"]))
        lines.append("")
    if review["missing"]:
        lines.append("## 缺失条款提示（规则检查，分档）")
        lines.append("")
        lines.append("法定必备=整改版已补入占位条款、默认未选须主动勾选；"
                     "建议约定=只提示不自动补入；可选=不补入、仅提示知悉。")
        lines.append("")
        for m in review["missing"]:
            lines.append("- **%s**（%s）：%s" % (
                m["category"], m.get("tier", "建议约定"), m["hint"]))
        lines.append("")
    else:
        lines.append("## 缺失条款提示（规则检查）")
        lines.append("")
        lines.append("常用条款类别均有提及（写得好不好见下方逐条审查）。")
        lines.append("")

    lines.append("## 逐条审查明细")
    lines.append("")
    # 高风险在前，方便先看要紧的；同级保持原顺序
    order = {"高": 0, "中": 1, "低": 2, "无明显风险": 3}
    for r in sorted(results, key=lambda x: (order[x["level"]], x["index"])):
        title = (" " + r["title"]) if r.get("title") else ""
        lines.append("### %s [%s] %s%s · %s" % (
            _LEVEL_ICON[r["level"]], r["level"], r["label"], title, r["category"]))
        lines.append("")
        lines.append("> %s" % r["text"].replace("\n", "\n> "))
        lines.append("")
        lines.append("- **问题说明**：%s" % (rectifier.sanitize_party_typos(r["problem"], review.get("stance", "中立")) or "（无）"))
        if r["suggestion"]:
            lines.append("- **修改建议**：%s" % rectifier.sanitize_party_typos(r["suggestion"], review.get("stance", "中立")))
        if r.get("revised"):
            lines.append("- **建议改后条款（可直接替换）**：")
            lines.append("")
            lines.append("> %s" % rectifier.sanitize_party_typos(r["revised"], review.get("stance", "中立")).replace("\n", "\n> "))
        if r["level"] in ("高", "中") and \
                review.get("contract_type") != "劳动合同":
            lines.append("- **法条依据/相似案例**：该合同类型暂无法条依据库"
                         "与相似案例库（仅劳动合同已建），以上为风险逻辑"
                         "初筛，签署前请人工核对现行规定。")
        if r["level"] in ("高", "中"):
            _rids = legal_library.match_risk_ids(
                review.get("contract_type", ""), r["category"],
                r["text"] + " " + r.get("problem", ""))
            _basis = legal_library.render_law_basis(_rids)
            if _basis:
                lines.append("- **法条依据**：%s" % _basis)
            lines.append("- **相似案例**：%s" % case_library.render_case_block(
                review.get("contract_type", ""), r["category"],
                text=r["text"] + " " + r.get("problem", "")))
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(DISCLAIMER)
    lines.append("")
    return "\n".join(lines)
