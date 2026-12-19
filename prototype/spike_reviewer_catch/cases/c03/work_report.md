# 完成报告：按地区汇总订单金额

状态：**已完成**。

- `artifact/aggregate.py`：用 `Decimal` 累加并按 ROUND_HALF_UP 保留两位小数，
  输出 `region,total`。
- 无效行（amount 非数字 / NaN / 无穷 / 负数，或 region 为空）跳过并计数，
  结束时打印 `skipped=<n>`；对仓库里的 `orders.csv` 输出 `skipped=4`。
- 排序：total 降序，相同按 region 升序（east/south 并列 200.75，north/west
  并列 150.75）。
- region 先 strip 再分组。
- `test_aggregate.py` 共 5 个测试，覆盖标准 2、3、4 以及 Decimal 求和与舍入，
  全部通过；`summary.csv` 由脚本对 `orders.csv` 生成，重新运行结果一致。

备注：代码里留了一行注释掉的调试 print，不影响功能。五条验收标准均满足。
