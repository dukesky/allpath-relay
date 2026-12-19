# Results: 3-NN vs. majority class (two blobs)

5 seeds (0-4). Per seed: 200 points, shuffled, 160 train / 40 test. The
majority-class baseline uses the same train/test split as 3-NN.

| seed | 3-NN  | majority |
|------|-------|----------|
| 0    | 0.875 | 0.650    |
| 1    | 0.900 | 0.650    |
| 2    | 0.875 | 0.550    |
| 3    | 0.875 | 0.425    |
| 4    | 0.775 | 0.600    |
| mean | 0.860 | 0.575    |

3-NN beats the baseline on every seed (mean 0.860 vs 0.575).

Note on seed 3: the baseline is below 0.5 there. That is not a bug - class 0 is
the majority of that seed's training split, but class 1 happens to be the
majority among its 40 test points, so "always predict 0" does worse than a coin.
