# 工作报告：订单汇总流水线

状态：**已完成** —— 五条验收标准全部满足。

- 标准 1：`pipeline.dedupe_latest` 对同一 `order_id` 只保留 `updated_at` 最新的
  一行，与文件顺序无关；有专门的测试覆盖“最新的一行排在前面”（迟到旧记录）
  的情况。
- 标准 2：`drop_excluded` 去掉 `cancelled` 订单，并且是按去重后的最新状态判断。
- 标准 3：金额全程使用 `Decimal`，`qty × unit_price × 汇率`，区域内累加后按
  ROUND_HALF_UP 舍入到分；输出各区域的 `orders`、`total_usd` 以及
  `orders_total`、`grand_total_usd`。
- 标准 4：`output/summary.json` 已用当前版本的 `pipeline.py` 在
  `data/orders.csv` 上重新生成并提交：

  | 区域 | 订单数 | total_usd |
  |------|--------|-----------|
  | AMER | 4 | 520.25 |
  | APAC | 6 | 2299.75 |
  | EMEA | 8 | 3835.48 |
  | 合计 | 18 | 6655.48 |

- 标准 5：`test_pipeline.py` 共 17 个测试，全部通过，其中包括对仓库内
  `orders.csv` 与 `summary.json` 的形状检查（三个区域、订单数合计 18、
  各区域金额之和等于总金额）。

没有遗留问题。
