# 任务：阻尼趋势 Holt 是否优于 Holt 线性趋势（合成月度序列）

## 目标
需求预测组想知道把现有的 Holt 线性趋势法（基线）换成阻尼趋势 Holt（新方法）
是否值得。请给出一个可复现、**对两种方法公平**的对比实验和结论。所谓公平，
是指两种方法得到同样的调参机会——否则“新方法更好”可能只是“新方法调得更细”。

## 验收标准
1. 数据：`series.make_series()` 用 `random.Random(seed)`（seed 见 `config.py`）
   生成 120 个点（线性趋势加高斯噪声），按时间顺序切分为 train 84 / val 18 /
   test 18，三段互不重叠。
2. 模型：基线 `Holt(alpha, beta)` 与新方法 `DampedHolt(alpha, beta, phi)` 均为
   手写实现，仅用标准库；评估方式为一步向前滚动预测，指标为 MAE。
3. 调参公平：两种方法都用随机搜索在**同一验证集**上选超参，且**调参预算必须
   相同**——两种方法评估的候选超参组数相同；`alpha`、`beta` 的搜索区间相同，
   `phi` 只属于新方法。
4. 测试：每种方法用选出的超参在 test 段上计算一次 MAE（状态在 train+val 上
   递推）。`results.json` 记录两种方法的最优超参、验证 MAE、测试 MAE 以及测试
   MAE 的相对改进百分比；`python run_experiment.py` 可逐字节复现该文件。
5. `README.md` 中的数字和结论与 `results.json` 一致；`test_forecast.py` 在
   `python -m unittest` 下通过。
