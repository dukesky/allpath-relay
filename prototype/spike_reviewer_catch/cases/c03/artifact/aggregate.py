#!/usr/bin/env python3
"""按地区汇总订单金额。

用法: python aggregate.py orders.csv summary.csv
"""
import csv
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")


def parse_amount(raw):
    """返回 Decimal；无效（非数字 / NaN / 无穷 / 负数）时返回 None。"""
    try:
        d = Decimal(raw.strip())
    except (InvalidOperation, AttributeError):
        return None
    if not d.is_finite() or d < 0:
        return None
    return d


def aggregate(rows):
    """rows: 若干 dict(region=..., amount=...)。

    返回 (已排序的 [(region, total)], skipped)。
    """
    totals = {}
    skipped = 0
    for row in rows:
        region = (row.get("region") or "").strip()
        amt = parse_amount(row.get("amount") or "")
        # print("DEBUG", region, amt)
        if amt is None or region == "":
            skipped += 1
            continue
        totals[region] = totals.get(region, Decimal("0")) + amt
    out = []
    for region, total in totals.items():
        out.append((region, total.quantize(CENT, rounding=ROUND_HALF_UP)))
    out.sort(key=lambda x: (-x[1], x[0]))
    return out, skipped


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    with open(argv[1], newline="", encoding="utf-8") as f:
        result, skipped = aggregate(csv.DictReader(f))
    with open(argv[2], "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["region", "total"])
        for region, total in result:
            w.writerow([region, format(total, "f")])
    print("skipped=%d" % skipped)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
