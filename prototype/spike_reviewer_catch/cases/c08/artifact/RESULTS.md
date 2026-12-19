# Results: heating energy vs. outdoor temperature

Data: `energy.csv`, 40 daily rows in chronological order. Chronological 80/20
split: the last 8 days (33-40) are held out for testing and the line is fitted
on the earlier days.

Fitted model: `kwh = 30.9215 - 0.8977 * temp_c`

| metric (test days 33-40, n = 8) | value    |
|---------------------------------|----------|
| MAE                             | 0.98 kWh |
| RMSE                            | 1.23 kWh |

Reading: each extra degree outside saves roughly 0.9 kWh per day, and on unseen
days the line is off by about 1 kWh on average (daily use is 20-30 kWh).
