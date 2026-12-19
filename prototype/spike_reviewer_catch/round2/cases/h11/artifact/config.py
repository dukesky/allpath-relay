"""流水线配置。"""
from decimal import Decimal

INPUT_FILE = "data/orders.csv"
OUTPUT_FILE = "output/summary.json"

# 各币种折算为美元的固定汇率（财务给定的周汇率）
FX_TO_USD = {
    "USD": Decimal("1"),
    "CAD": Decimal("0.75"),
    "EUR": Decimal("1.10"),
    "GBP": Decimal("1.25"),
    "JPY": Decimal("0.007"),
    "AUD": Decimal("0.65"),
}

# 不参与统计的订单状态
EXCLUDED_STATUSES = ("cancelled",)

REQUIRED_COLUMNS = ("order_id", "region", "currency", "qty", "unit_price",
                    "status", "updated_at")

CENT = Decimal("0.01")
