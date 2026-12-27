"""整数或等题数题均分的必要条件筛查，规模允许时枚举频数验证。"""
import csv
import itertools
import math
import re
import sys
from fractions import Fraction as Q

FIELDS = "id location n low high items mean sd scheme".split()
MAX_COMBINATIONS = 100000
MAX_SUMS = 5000


def interval(value):
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", value) or len(value) > 30:
        raise ValueError("需按原表填写十进制数")
    half = Q(1, 2 * 10 ** len(value.partition(".")[2]))
    return Q(value) - half, Q(value) + half


def integer(value):
    if not re.fullmatch(r"[+-]?[0-9]{1,9}", value):
        raise ValueError("人数、计分上下限和题数须为整数")
    return int(value)


def check(row):
    n, low, high, items = (integer(row[k]) for k in ("n", "low", "high", "items"))
    if row["scheme"] != "complete_equal" or not row["location"].strip():
        raise ValueError("需确认原表位置、等权整数计分、全员完整且逐人未先舍入")
    if not (1 <= n and low < high and items >= 1):
        raise ValueError("请检查 n、题数和计分范围")
    lower, upper = interval(row["mean"])
    # 将每人题均分乘题数，再平移至 [0, width]。边界取闭区间，兼容舍入平局。
    base = low * items
    width = (high - low) * items
    first = max(0, math.ceil(n * (items * lower - base)))
    last = min(n * width, math.floor(n * (items * upper - base)))
    if row["sd"]:
        sd_left, sd_right = interval(row["sd"])
        if n == 1 or Q(row["sd"]) < 0:
            raise ValueError("样本 SD 需非负且 n 至少为 2")
    if first > last:
        return "incompatible", "均值区间内无可行整数总分", ""
    if not row["sd"]:
        return "compatible", "仅均值存在可行总分", str(first + n * base)
    if last - first + 1 > MAX_SUMS:
        return "unresolved", "候选总分过多，未完成联合检查", ""

    # T 为平移后总分，S 为平方和。样本方差等于 (S - T²/n) / ((n-1) * items²)。
    factor = (n - 1) * items ** 2
    s_min = factor * max(0, sd_left) ** 2
    s_max = factor * sd_right ** 2
    feasible = {}
    for total in range(first, last + 1):
        center = Q(total ** 2, n)
        a, r = divmod(total, n)
        b, u = divmod(total, width)
        # 固定总和时，尽量均分使平方和最小，尽量推向端点使之最大。
        lo = max(math.ceil(center + s_min), (n - r) * a * a + r * (a + 1) ** 2)
        hi = min(math.floor(center + s_max), b * width * width + u * u)
        lo += (total - lo) % 2  # 整数的平方与自身同奇偶
        if lo <= hi:
            feasible[total] = lo, hi
    if not feasible:
        return "incompatible", "所有候选总分均不满足平方和界限或奇偶性", ""
    if max(n, width) > 2000 or math.comb(n + width, width) > MAX_COMBINATIONS:
        return "unresolved", "必要条件通过，超出穷举预算", ""
    for values in itertools.combinations_with_replacement(range(width + 1), n):
        total = sum(values)
        if total in feasible:
            lo, hi = feasible[total]
            if lo <= sum(x * x for x in values) <= hi:
                return "compatible", "存在可行频数分布", str(total + n * base)
    return "incompatible", "枚举全部频数分布后无解", ""


def run(path, out=None):
    with open(path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != FIELDS:
            raise ValueError("应按示例提供列 " + ",".join(FIELDS))
        rows = list(reader)
    if not rows or any(None in r or None in r.values() or not r["id"].strip() for r in rows):
        raise ValueError("空文件、空 ID 或行列错位")
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("重复的检查 ID")
    writer = csv.writer(out or sys.stdout)
    writer.writerow(FIELDS + ["status", "reason", "possible_total"])
    for row in rows:
        try:
            result = check(row)
        except ValueError as exc:
            result = "skip", str(exc), ""
        writer.writerow([row[key] for key in FIELDS] + list(result))
