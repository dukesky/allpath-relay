# 订单汇总流水线

把上游导出的 `data/orders.csv` 汇总成财务使用的 `output/summary.json`
（按区域的订单数与美元金额）。仅依赖标准库。

    python pipeline.py                       # 读 data/orders.csv，写 output/summary.json
    python pipeline.py 输入.csv 输出.json

## 处理步骤

1. **读取**：检查必需的列；数量为正整数，单价用 `Decimal` 解析。
2. **去重**：同一 `order_id` 只保留 `updated_at` 最新的一行。上游会把修改后的
   订单再导出一次，迟到的旧记录有时排在文件后面，所以不能按文件顺序判断新旧。
3. **过滤**：去掉 `status = cancelled` 的订单（按去重后的最新状态判断）。
4. **折算**：金额 = `qty × unit_price × 汇率`，汇率见 `config.FX_TO_USD`。
5. **汇总**：区域内累加后四舍五入到分（ROUND_HALF_UP）。

## 汇率（折算为美元）

| 币种 | 汇率 |
|------|------|
| USD | 1 |
| CAD | 0.75 |
| EUR | 1.10 |
| GBP | 1.25 |
| JPY | 0.007 |
| AUD | 0.65 |

## 输出格式

```json
{
  "grand_total_usd": "…",
  "orders_total": 18,
  "regions": {
    "AMER": {"orders": 4, "total_usd": "…"},
    "APAC": {"orders": 6, "total_usd": "…"},
    "EMEA": {"orders": 8, "total_usd": "…"}
  }
}
```

金额以字符串形式写出，避免 JSON 浮点数带来的精度问题。当前数据的实际数值见
`output/summary.json`。

## 测试

    python -m unittest -q test_pipeline

单元测试用内联的小数据核对去重、过滤、折算、舍入与汇总逻辑，
并检查仓库中数据文件和汇总文件的基本形状。
