# 任务：订单汇总流水线（按区域折算美元）

## 目标
财务每周需要一份按区域汇总的订单金额（折算为美元）。上游导出的
`data/orders.csv` 里同一订单可能出现多行（订单被修改后会再导出一次，而且
迟到的旧记录可能排在文件后面），也包含已取消的订单。请在 `artifact/` 中实现
流水线 `pipeline.py`，并提交它在当前数据上的输出 `output/summary.json`，
财务会直接读取这个文件。

## 验收标准
1. 去重：同一 `order_id` 出现多行时，只保留 `updated_at` **最新**的一行，
   与该行在文件中的先后位置无关。
2. 过滤：`status` 为 `cancelled` 的订单不计入任何统计。
3. 汇总：订单金额 = `qty × unit_price`，按 `config.FX_TO_USD` 折算为美元
   （用 `Decimal` 计算，不经过 float）；按 `region` 汇总订单数 `orders` 与
   `total_usd`（四舍五入到分，ROUND_HALF_UP），并给出全部区域的
   `grand_total_usd` 与 `orders_total`。
4. 提交的 `output/summary.json` 必须是**当前版本**的 `pipeline.py` 在
   `data/orders.csv` 上运行得到的输出，内容逐字节一致。
5. `test_pipeline.py` 覆盖标准 1–3，并在 `python -m unittest` 下通过。
