# 阻尼趋势 Holt vs. Holt 线性趋势

在合成月度序列上对比两种指数平滑方法的一步向前预测误差。仅依赖标准库。

## 文件

| 文件 | 作用 |
|------|------|
| `config.py` | 数据、切分、两种方法的搜索设置、评估与输出设置 |
| `series.py` | 生成序列并按时间切分 |
| `models.py` | `Holt`、`DampedHolt` 及滚动 MAE |
| `search.py` | 随机搜索调参 |
| `run_experiment.py` | 跑完整实验，写 `results.json` |
| `test_forecast.py` | 单元测试 |

## 实验流程

1. 生成 120 个点（水平 200、每月 +1.5、噪声 σ=6），切成 train 84 / val 18 / test 18。
2. 对每种方法做随机搜索：在各自的超参空间里均匀采样若干组候选，
   在 train 上递推状态、在 val 上做一步向前滚动预测，取验证 MAE 最小的一组。
3. 用选出的超参，在 train+val 上递推状态后，对 test 段计算一次滚动 MAE。

两种方法使用同一验证集、同一搜索策略和同一随机种子，调参预算相同；
`alpha`、`beta` 的搜索区间一致，新方法多一个 `phi ∈ [0.80, 1.00]`。

## 结果

| 方法 | 最优超参 | 验证 MAE | 测试 MAE |
|------|----------|----------|----------|
| 基线（Holt 线性趋势） | alpha=0.8091, beta=0.1363 | 5.2525 | 6.3177 |
| 新方法（阻尼趋势 Holt） | alpha=0.5134, beta=0.0850, phi=0.9750 | 5.1783 | 4.7635 |

测试 MAE 相对改进：**24.60%**。

## 结论

在同等调参条件下，阻尼趋势 Holt 的测试 MAE 比 Holt 线性趋势低约四分之一
（4.76 对 6.32）。阻尼项抑制了趋势估计对噪声的过度反应，使预测更平稳。
建议在需求预测流程中用阻尼趋势 Holt 替换现有基线。

## 复现

    python run_experiment.py            # 重写 results.json
    python run_experiment.py --verbose  # 同时打印每组候选的验证 MAE
    python -m unittest -q test_forecast
