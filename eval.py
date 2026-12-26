# -*- coding: utf-8 -*-
"""评估层：埋雷合同测召回（检出率）。

每份示例合同预先埋入已知风险点（见 samples/埋坑清单.md），
审查后按条款序号核对：预期有风险的条款被标为高/中 = 检出；
标为低/无明显风险 = 漏检。输出每份与总体的召回率。
用法：python eval.py（真实调用模型，4 份示例全跑）
注意：召回只测「埋的坑找没找到」，误报需人工复核报告另行统计。
"""
import os
import sys

import llm_client
import reviewer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# (示例文件, 合同类型, 预期有风险的条款序号集合)
EXPECTED = [
    ("sample_01_设备采购合同_虚构.txt", "采购", {2, 3, 4, 5, 6, 7, 8, 9, 10}),
    ("sample_02_软件服务合同_虚构.txt", "服务", {1, 2, 3, 4, 5, 6, 7}),
    ("sample_03_劳动合同_虚构.txt", "劳动合同", {1, 2, 3, 4, 5, 6, 7, 8, 9}),
    ("sample_04_房屋租赁合同_虚构.txt", "租赁", {2, 3, 5, 6, 7, 8}),
    ("sample_05_变压器采购合同_虚构.txt", "采购", {1, 2, 3, 4, 5, 6, 7, 8, 9}),
    ("sample_06_自动化产线采购合同_虚构.txt", "采购", {1, 2, 3, 4, 5, 6, 7, 8, 9}),
    ("sample_07_电机采购合同_虚构.txt", "采购", {1, 2, 3, 4, 6}),
    ("sample_08_应届生劳动合同_虚构.txt", "劳动合同", {1, 2, 3, 4, 5, 6, 7, 8, 9}),
    ("sample_09_销售岗劳动合同_虚构.txt", "劳动合同", {2, 3, 4, 5, 6, 7, 8, 9}),
    ("sample_10_劳务派遣合同_虚构.txt", "劳务派遣", {1, 2, 3, 4, 5, 6, 7, 8}),
    ("sample_11_二房东转租合同_虚构.txt", "租赁", {1, 2, 3, 4, 5, 6, 7, 8}),
    ("sample_12_整租公寓合同_虚构.txt", "租赁", {2, 5, 6, 7}),
    ("sample_13_软件外包开发合同_虚构.txt", "服务", {1, 2, 3, 4, 5, 6, 7, 8, 9}),
    ("sample_14_云服务运维合同_虚构.txt", "服务", {5, 6, 7, 8}),
    ("sample_15_产线派遣合同_虚构.txt", "劳务派遣", {1, 2, 3, 4, 5, 6, 7, 8}),
    ("sample_16_仓储派遣合同_虚构.txt", "劳务派遣", {5, 6, 7}),
    ("sample_17_办公用品买卖合同_虚构.txt", "普通采购", {1, 2, 3, 4, 5, 6, 7, 8}),
    ("sample_18_建材买卖合同_虚构.txt", "普通采购", {1, 2, 3, 4, 5, 6, 7, 8}),
    ("sample_19_电子元器件买卖合同_虚构.txt", "普通采购", set()),
]

# 正常条款（测误报）：标高/中 = 误报
NORMAL = {
    "sample_07_电机采购合同_虚构.txt": {7, 8},
    "sample_09_销售岗劳动合同_虚构.txt": {1},
    "sample_12_整租公寓合同_虚构.txt": {1, 3, 4, 8},
    "sample_14_云服务运维合同_虚构.txt": {1, 2, 3, 4},
    "sample_16_仓储派遣合同_虚构.txt": {1, 2, 3, 4, 8},
    "sample_19_电子元器件买卖合同_虚构.txt": {1, 2, 3, 4, 5, 6, 7, 8},
}


def score(review, expected_indexes):
    """返回 (检出数, 预期数, 漏检序号列表)。高/中算检出。"""
    by_index = {r["index"]: r["level"] for r in review["results"]}
    missed = [i for i in sorted(expected_indexes)
              if by_index.get(i) not in ("高", "中")]
    return len(expected_indexes) - len(missed), len(expected_indexes), missed


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    rows = [r for r in EXPECTED if not argv or any(a in r[0] for a in argv)]
    total_hit = total_exp = 0
    total_other = total_results = 0
    total_fp = total_normal = 0
    for name, ctype, expected in rows:
        path = os.path.join(BASE_DIR, "samples", name)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        review = reviewer.review_contract(
            text, llm_client.chat, stance="中立", contract_type=ctype)
        hit, exp, missed = score(review, expected)
        total_hit += hit
        total_exp += exp
        other = sum(1 for r in review["results"] if r["category"] == "其他")
        total_other += other
        total_results += len(review["results"])
        normal = NORMAL.get(name, set())
        by_index = {r["index"]: r["level"] for r in review["results"]}
        fp = [i for i in sorted(normal) if by_index.get(i) in ("高", "中")]
        total_fp += len(fp)
        total_normal += len(normal)
        print("%s：检出 %d/%d%s，其他类别 %d/%d%s" % (
            name, hit, exp,
            ("，漏检条款 " + str(missed)) if missed else "",
            other, len(review["results"]),
            ("，正常条款误报 " + str(fp)) if fp else ""))
        print("  token: %s" % (review.get("usage") or {}).get("total_tokens", "?"))
        for r in review["results"]:
            print("  条款%d [%s·%s] %s" % (r["index"], r["level"], r["category"], r["label"]))
    print("总体召回：%d/%d = %.1f%%" % (
        total_hit, total_exp, 100.0 * total_hit / total_exp if total_exp else 0))
    print("分类「其他」占比：%d/%d = %.1f%%（目标 <15%%）" % (
        total_other, total_results,
        100.0 * total_other / total_results if total_results else 0))
    if total_normal:
        print("正常条款误报：%d/%d" % (total_fp, total_normal))
    return 0


if __name__ == "__main__":
    sys.exit(main())
