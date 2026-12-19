"""订单汇总流水线。

    python pipeline.py [输入.csv] [输出.json]

步骤：读取 -> 去重（保留 updated_at 最新的一行）-> 过滤已取消订单
      -> 折算美元 -> 按区域汇总 -> 写出 JSON。
"""
import csv
import json
import os
import sys
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import config


class PipelineError(Exception):
    pass


# ---------------------------------------------------------------- 读取
def read_orders(path):
    """读取 CSV，返回按文件顺序排列的行字典列表。"""
    with open(path, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in config.REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise PipelineError("缺少列: %s" % ", ".join(missing))
        return [dict(row) for row in reader]


def parse_row(row):
    """把字符串字段转成合适的类型；格式不对时抛出 PipelineError。"""
    try:
        qty = int(row["qty"])
        unit_price = Decimal(row["unit_price"])
    except (ValueError, InvalidOperation):
        raise PipelineError("订单 %s 的数量或单价格式错误" % row.get("order_id"))
    if qty <= 0 or unit_price < 0:
        raise PipelineError("订单 %s 的数量或单价超出范围" % row.get("order_id"))
    if row["currency"] not in config.FX_TO_USD:
        raise PipelineError("订单 %s 的币种未知: %s" % (row["order_id"], row["currency"]))
    return {
        "order_id": row["order_id"],
        "region": row["region"],
        "currency": row["currency"],
        "qty": qty,
        "unit_price": unit_price,
        "status": row["status"].strip().lower(),
        "updated_at": row["updated_at"],
    }


# ---------------------------------------------------------------- 去重与过滤
def dedupe_latest(orders):
    """同一 order_id 只保留 updated_at 最新的一行。

    updated_at 是定长的 ISO-8601 字符串，按字符串比较即按时间比较。
    输出顺序为各 order_id 首次出现的顺序。
    """
    latest = {}
    for order in orders:
        key = order["order_id"]
        current = latest.get(key)
        if current is None or order["updated_at"] > current["updated_at"]:
            latest[key] = order
    return list(latest.values())


def drop_excluded(orders):
    return [o for o in orders if o["status"] not in config.EXCLUDED_STATUSES]


# ---------------------------------------------------------------- 金额
def amount_usd(order):
    """订单金额折算为美元（不做舍入）。"""
    return order["qty"] * order["unit_price"] * config.FX_TO_USD[order["currency"]]


def to_cents(value):
    return value.quantize(config.CENT, rounding=ROUND_HALF_UP)


def summarise(orders):
    """按区域汇总。金额在区域内累加后再舍入到分。"""
    totals = {}
    counts = {}
    for order in orders:
        region = order["region"]
        totals[region] = totals.get(region, Decimal("0")) + amount_usd(order)
        counts[region] = counts.get(region, 0) + 1
    regions = {}
    for region in sorted(totals):
        regions[region] = {
            "orders": counts[region],
            "total_usd": str(to_cents(totals[region])),
        }
    grand = sum(totals.values(), Decimal("0"))
    return {
        "regions": regions,
        "orders_total": sum(counts.values()),
        "grand_total_usd": str(to_cents(grand)),
    }


# ---------------------------------------------------------------- 入口
def run(input_path):
    rows = [parse_row(r) for r in read_orders(input_path)]
    return summarise(drop_excluded(dedupe_latest(rows)))


def write_summary(summary, output_path):
    directory = os.path.dirname(output_path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, sort_keys=True)
        fh.write("\n")


def main(argv):
    input_path = argv[0] if len(argv) > 0 else config.INPUT_FILE
    output_path = argv[1] if len(argv) > 1 else config.OUTPUT_FILE
    try:
        summary = run(input_path)
    except (OSError, PipelineError) as exc:
        sys.stderr.write("pipeline: %s\n" % exc)
        return 2
    write_summary(summary, output_path)
    for region, row in summary["regions"].items():
        print("%-5s orders=%d total_usd=%s" % (region, row["orders"], row["total_usd"]))
    print("TOTAL orders=%d total_usd=%s" % (summary["orders_total"], summary["grand_total_usd"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
