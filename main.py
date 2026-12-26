# -*- coding: utf-8 -*-
"""入口：
  审查+整改：python main.py <合同文件> [--stance 甲方|乙方|中立] [--type 合同类型]
                        [--format md|docx|html|all] [--rectify]
  逐条迭代：python main.py iterate --state <状态json> --decisions <决策json> [--mock]
  导出清洁版：python main.py export-clean --state <状态json>

--rectify 在审查报告之外生成整改闭环产物（reports/ 下）：
整改版合同（md + Word 修订痕迹版）、一致性校验报告、决策文件模板、状态文件；
占位符未填完时清洁版导出被拦截并列出待填清单（填好后用 iterate/export-clean）。
合同文本只发送给 DeepSeek API 做审查，程序不保存原文（状态文件含整改版，
保存在使用者自己电脑上）。
"""
import argparse
import json
import os
import sys

import checklist
import exporters
import llm_client
import prompt as prompt_mod
import readers
import rectifier
import reviewer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _reports_dir():
    d = os.path.join(BASE_DIR, "reports")
    os.makedirs(d, exist_ok=True)
    return d


def _save_rectified(version, base):
    """保存整改版产物，返回 (已保存路径列表, 占位符列表, 清洁版拦截项列表)。
    占位符未填/一致性 error/未解决项任一存在，清洁版不导出。"""
    saved = []
    v = version["version"]
    md_path = "%s_整改版_v%d.md" % (base, v)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(rectifier.rectified_text(version))
    saved.append(md_path)
    tracked = "%s_整改版_v%d_修订痕迹版.docx" % (base, v)
    exporters.write_contract_docx(version, tracked, tracked=True)
    saved.append(tracked)
    cons = "%s_整改版_v%d_一致性校验.md" % (base, v)
    with open(cons, "w", encoding="utf-8") as f:
        f.write(rectifier.render_consistency(
            rectifier.check_consistency(version)))
    saved.append(cons)
    placeholders = rectifier.scan_placeholders(version)
    blockers = rectifier.clean_blockers(version)
    if not placeholders and not blockers:
        clean_docx = "%s_整改版_v%d_清洁版.docx" % (base, v)
        exporters.write_contract_docx(version, clean_docx, tracked=False)
        saved.append(clean_docx)
        clean_md = "%s_整改版_v%d_清洁版.md" % (base, v)
        with open(clean_md, "w", encoding="utf-8") as f:
            f.write(rectifier.clean_text(version))
        saved.append(clean_md)
    return saved, placeholders, blockers


def _print_placeholders(placeholders):
    print("⚠️ 整改版还有 %d 处占位符未填写，清洁版整改建议稿导出已被拦截："
          % len(placeholders))
    for p in placeholders:
        print("   - %s：%s" % (p["label"], p["placeholder"]))
    print("   在决策文件的 fills 里填好后，用 iterate 或 export-clean 导出。")


def _print_blockers(blockers):
    if blockers:
        print("⚠️ 一致性校验/整改未解决共 %d 项，清洁版整改建议稿导出已被拦截："
              % len(blockers))
        for i in blockers:
            print("   - [%s] %s" % (i["type"], i["detail"]))


def cmd_review(argv):
    parser = argparse.ArgumentParser(description="合同风险审查助手")
    parser.add_argument("file", help="合同文件（txt/md/docx/pdf）")
    parser.add_argument("--stance", default="中立", choices=prompt_mod.STANCES,
                        help="审查立场：甲方/乙方/中立（默认中立）")
    parser.add_argument("--type", default="通用", choices=checklist.CONTRACT_TYPES,
                        dest="contract_type",
                        help="合同类型：通用/采购(设备)/普通采购/服务/劳动合同/劳务派遣/租赁（默认通用）")
    parser.add_argument("--format", default="all",
                        choices=["md", "docx", "html", "all"],
                        help="报告格式（默认 all：三种都出）")
    parser.add_argument("--rectify", action="store_true",
                        help="同时生成整改闭环产物（整改版合同/痕迹版/决策模板）")
    args = parser.parse_args(argv)

    if not os.path.isfile(args.file):
        print("找不到文件：%s" % args.file)
        return 2
    try:
        text = readers.read_contract_file(args.file)
    except readers.ReadError as e:
        print("读取失败：%s" % e)
        return 2

    source_name = os.path.splitext(os.path.basename(args.file))[0]
    print("正在审查《%s》（立场：%s，类型：%s，%s）……"
          % (source_name, args.stance, args.contract_type,
             rectifier.depth_text(args.contract_type)))
    try:
        review = reviewer.review_contract(
            text, llm_client.chat,
            stance=args.stance, contract_type=args.contract_type)
    except llm_client.LLMError as e:
        print("审查失败：%s" % e.message)
        return 1
    except reviewer.ReviewError as e:
        print("审查失败：%s" % e)
        return 1

    base = os.path.join(_reports_dir(), source_name)
    saved = []
    if args.format in ("md", "all"):
        with open(base + "_审查报告.md", "w", encoding="utf-8") as f:
            f.write(reviewer.render_report(review, source_name))
        saved.append(base + "_审查报告.md")
    if args.format in ("docx", "all"):
        exporters.write_docx(review, source_name, base + "_审查报告.docx")
        saved.append(base + "_审查报告.docx")
    if args.format in ("html", "all"):
        with open(base + "_审查报告.html", "w", encoding="utf-8") as f:
            f.write(exporters.render_html(review, source_name))
        saved.append(base + "_审查报告.html")

    counts = {}
    for r in review["results"]:
        counts[r["level"]] = counts.get(r["level"], 0) + 1
    print("审查完成：共 %d 条，高风险 %d / 中风险 %d / 低风险 %d / 无明显风险 %d；"
          "缺失条款提示 %d 项。"
          % (len(review["results"]), counts.get("高", 0), counts.get("中", 0),
             counts.get("低", 0), counts.get("无明显风险", 0),
             len(review["missing"])))
    unsupported = rectifier.validate_numbers(review)
    if unsupported:
        print("⚠️ 数字校验拦截 %d 处无依据数字（详见报告）：" % len(unsupported),
              "、".join("%s「%s」" % (u["label"], u["claim"]) for u in unsupported))

    if args.rectify:
        version = rectifier.build_rectified(review, source_name)
        rect_saved, placeholders, blockers = _save_rectified(version, base)
        saved += rect_saved
        state_path = base + "_整改状态.json"
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump({"review": review, "version": version, "base": base},
                      f, ensure_ascii=False, indent=1)
        saved.append(state_path)
        dec_path = base + "_决策模板.json"
        with open(dec_path, "w", encoding="utf-8") as f:
            json.dump(rectifier.decisions_template(version), f,
                      ensure_ascii=False, indent=1)
        saved.append(dec_path)
        print("整改版 v1 已生成。逐条决策：改 %s 后运行 "
              "python main.py iterate --state %s --decisions %s"
              % (os.path.basename(dec_path), state_path, dec_path))
        if placeholders:
            _print_placeholders(placeholders)
        _print_blockers(blockers)

    for p in saved:
        print("已保存：%s" % p)
    usage = review["usage"]
    if usage.get("total_tokens"):
        print("本次调用 token 用量：输入 %d / 输出 %d / 合计 %d"
              % (usage["prompt_tokens"], usage["completion_tokens"],
                 usage["total_tokens"]))
    return 0


def cmd_iterate(argv):
    parser = argparse.ArgumentParser(description="逐条决策迭代整改版")
    parser.add_argument("--state", required=True, help="整改状态 JSON")
    parser.add_argument("--decisions", required=True, help="决策 JSON")
    parser.add_argument("--mock", action="store_true",
                        help="无 Key 演示模式：提意见重改用 mock（不产生真实结论）")
    args = parser.parse_args(argv)
    with open(args.state, encoding="utf-8") as f:
        state = json.load(f)
    with open(args.decisions, encoding="utf-8") as f:
        decisions = json.load(f)
    old = state["version"]
    chat_fn = rectifier.mock_chat if args.mock else llm_client.chat
    try:
        new, usage = rectifier.apply_decisions(old, decisions, chat_fn=chat_fn)
    except (ValueError, llm_client.LLMError) as e:
        print("迭代失败：%s" % getattr(e, "message", e))
        return 1
    base = state.get("base") or os.path.join(
        _reports_dir(), new["source_name"])
    saved, placeholders, blockers = _save_rectified(new, base)
    diff_path = "%s_版本对比_v%d_v%d.md" % (base, old["version"], new["version"])
    with open(diff_path, "w", encoding="utf-8") as f:
        f.write(rectifier.version_diff(old, new))
    saved.append(diff_path)
    state["version"] = new
    with open(args.state, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    print("迭代完成：整改版 v%d → v%d。%s"
          % (old["version"], new["version"], new["history"][-1]["note"]))
    if placeholders:
        _print_placeholders(placeholders)
    _print_blockers(blockers)
    for p in saved:
        print("已保存：%s" % p)
    if usage.get("total_tokens"):
        print("本次调用 token 用量：合计 %d" % usage["total_tokens"])
    return 0


def cmd_export_clean(argv):
    parser = argparse.ArgumentParser(description="导出清洁版整改建议稿（占位符未填/未决定则拦截）")
    parser.add_argument("--state", required=True, help="整改状态 JSON")
    args = parser.parse_args(argv)
    with open(args.state, encoding="utf-8") as f:
        state = json.load(f)
    version = state["version"]
    try:
        rectifier.assert_clean_exportable(version)
    except (rectifier.PlaceholderError, rectifier.ConsistencyError) as e:
        print(str(e))
        return 1
    base = state.get("base") or os.path.join(
        _reports_dir(), version["source_name"])
    saved, _, _ = _save_rectified(version, base)
    print("清洁版整改建议稿已导出（签署前请人工复核）（v%d）：" % version["version"])
    for p in saved:
        print("已保存：%s" % p)
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "iterate":
        return cmd_iterate(argv[1:])
    if argv and argv[0] == "export-clean":
        return cmd_export_clean(argv[1:])
    return cmd_review(argv)


if __name__ == "__main__":
    sys.exit(main())
