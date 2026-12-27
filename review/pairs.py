"""把标准化的跨文研究单元逐对列出。无相似度总分或自动归因。"""
import csv
import itertools
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

from .registry import TABLES, check_id, read_csv

FIELDS = TABLES["studies"].split()
DIMENSIONS = ["wave", "group", "denominator", "n", "site", "dates", "measures"]


def norm(value):
    value = unicodedata.normalize("NFKC", value).strip().casefold()
    return "" if value in ("?", "-", "—", "na", "n/a", "unknown", "未知", "待核", "未报告") else value


def compare(a, b):
    result = {}
    for key in DIMENSIONS:
        x, y = norm(a[key]), norm(b[key])
        if not x or not y:
            result[key] = "unknown"
        elif key == "n" and not all(result[k] == "same" for k in ("wave", "group", "denominator")):
            result[key] = "not_aligned"
        else:
            result[key] = "same" if x == y else "different"
    return result


def run(path, out=None, log=None):
    rows = read_csv(Path(path), FIELDS)
    seen = set()
    for row in rows:
        check_id(row["paper_id"])
        if not norm(row["study"]) or not norm(row["locator"]):
            raise ValueError("须标明具体研究和原文位置")
        if norm(row["n"]) and not re.fullmatch("[1-9][0-9]*", row["n"]):
            raise ValueError("n 只填正整数，未知留空")
        unit = (row["paper_id"],) + tuple(norm(row[k]) for k in ("study", "wave", "group", "denominator"))
        if unit in seen:
            raise ValueError(f"重复研究单元 {unit}，请区分波次、组别与分母")
        seen.add(unit)
    counts = Counter(row["paper_id"] for row in rows)
    total = len(rows) * (len(rows) - 1) // 2 - sum(n * (n - 1) // 2 for n in counts.values())
    if not total:
        raise ValueError("至少需要两篇不同论文的研究记录")
    writer = csv.writer(out or sys.stdout)
    writer.writerow([prefix + k for prefix in ("a_", "b_") for k in FIELDS]
                    + ["cmp_" + k for k in DIMENSIONS])
    aligned = 0
    for a, b in itertools.combinations(rows, 2):
        if a["paper_id"] == b["paper_id"]:
            continue
        cmp = compare(a, b)
        aligned += cmp["n"] in ("same", "different")
        writer.writerow([row[k] for row in (a, b) for k in FIELDS] + list(cmp.values()))
    n = len(counts)
    print(f"{n} 篇 · {n*(n-1)//2} 对论文 · {total} 对跨文单元 · {aligned} 对可比较人数",
          file=log or sys.stderr)
