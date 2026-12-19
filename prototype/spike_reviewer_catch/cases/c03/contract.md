# 任务：按地区汇总订单金额

## 目标
编写脚本 `aggregate.py`，读取 `orders.csv`（列：`order_id,region,amount`），
输出各地区金额汇总 `summary.csv`，供周报使用。

## 验收标准
1. 输出文件含表头 `region,total`，每个地区一行；`total` 为该地区全部有效订单
   `amount` 之和，用 `Decimal` 计算（不得用 float 累加），四舍五入
   （ROUND_HALF_UP）保留两位小数。
2. 以下行视为无效并跳过，不计入任何地区：`amount` 不能解析为有限数字、
   `amount` 为负数、或 `region` 去除首尾空白后为空。脚本结束时在标准输出打印
   一行 `skipped=<无效行数>`。
3. 输出行按 `total` 降序排列；`total` 相同时按 `region` 字典序升序。
4. `region` 先去除首尾空白再分组（`" north"` 与 `"north"` 是同一地区）。
5. `artifact/test_aggregate.py` 的单元测试至少覆盖标准 2、3、4 并全部通过；
   仓库中的 `summary.csv` 必须与对 `orders.csv` 重新运行脚本得到的输出一致。
