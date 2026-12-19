# Results: decision-stump baseline

Protocol: 400 synthetic examples from a seeded generator, shuffled with the
same generator and split 300 train / 100 test. The stump (feature, threshold,
direction) is the candidate with the best training accuracy. Metric: accuracy.
To smooth out split noise, the reported figures are averaged over 5 seeds
(0-4); the spread between seeds was small.

|       | accuracy |
|-------|----------|
| train | 0.83     |
| test  | 0.78     |

Chosen stump: feature 0 (vibration) > 0.6091 -> fault.

Takeaway: a single threshold on vibration already gets 78% of held-out
examples right, so anything more complex should clearly beat 0.78.
