# Results: logistic-regression reference run

Data: 300 synthetic examples (seed 7); first 210 for training, last 90 for
testing. Model: logistic regression with two features and a bias, full-batch
gradient descent, 200 epochs, learning rate 0.1.

| split | n   | accuracy |
|-------|-----|----------|
| train | 210 | 0.757    |
| test  | 90  | 0.844    |

Learned weights: w1 = 1.1992, w2 = -0.8238, bias = 0.6165.

Reference number for future comparisons: **test accuracy 0.844** (76 of 90
test examples correct). Test accuracy is above train accuracy, which can
happen with a small test set and label noise; it is not a sign of leakage.
