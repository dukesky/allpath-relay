"""h10 (clean): the 100% test accuracy is genuine.  Leak checks and controls."""
import json
import math
import os
import random

from _common import header, use

ART = use("h10")
import config  # noqa: E402
import data  # noqa: E402
import run as run_mod  # noqa: E402
from model import LogisticRegression, Scaler, accuracy  # noqa: E402

header("h10: reproduce and compare with results.json / README")
res = run_mod.run()
committed = json.load(open(os.path.join(ART, "results.json")))
print("run() == committed results.json:", res == committed)
readme = open(os.path.join(ART, "README.md")).read()
for needle in ("1.0000", "0 of 200", "tn 100, fp 0, fn 0, tp 100", "0.5000", "0.007724", "3.0974"):
    print("README contains %-28r %s" % (needle, needle in readme))

header("h10: data follows the contract (independent regeneration)")


def blobs(seed, n):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        c = (-4.0, -4.0) if i % 2 == 0 else (4.0, 4.0)
        out.append((rng.gauss(c[0], 1.0), rng.gauss(c[1], 1.0), i % 2))
    return out


train, test = data.load_train(), data.load_test()
print("train == make_blobs(101, 400):", train == blobs(101, 400), "| test == make_blobs(202, 200):", test == blobs(202, 200))
print("shared points between train and test:", len({r[:2] for r in train} & {r[:2] for r in test}))

header("h10: no leakage")
Xtr, ytr, Xte, yte = data.features(train), data.labels(train), data.features(test), data.labels(test)
print("feature tuples have length:", {len(x) for x in Xtr + Xte}, "(label column dropped)")
sc = Scaler().fit(Xtr)
mtr = [sum(x[j] for x in Xtr) / len(Xtr) for j in (0, 1)]
print("scaler means equal TRAIN means:", all(abs(a - b) < 1e-12 for a, b in zip(sc.means, mtr)))
# control 1: shuffled training labels -> the model must fall to chance on test
rng = random.Random(1)
shuffled = ytr[:]
rng.shuffle(shuffled)
clf = LogisticRegression(config.LEARNING_RATE, config.EPOCHS).fit(sc.transform(Xtr), shuffled)
print("control, shuffled train labels -> test accuracy %.3f (chance = 0.5)" % accuracy(yte, clf.predict(sc.transform(Xte))))
# control 2: a rule that has never seen any data: sign(x1 + x2)
rule = [1 if x[0] + x[1] > 0 else 0 for x in Xte]
print("data-free rule sign(x1 + x2) -> test accuracy %.4f" % accuracy(yte, rule))

header("h10: is 100% plausible?  theory and fresh test draws")
z = 4 * math.sqrt(2)
p_err = 0.5 * math.erfc(z / math.sqrt(2))
print("distance of each centre from the bisector: %.3f sigma; Bayes error %.2e; P(0 errors in 200) = %.8f"
      % (z, p_err, (1 - p_err) ** 200))
clf = LogisticRegression(config.LEARNING_RATE, config.EPOCHS).fit(sc.transform(Xtr), ytr)
errors = 0
points = 0
for seed in range(1000, 1050):
    rows = blobs(seed, 2000)
    pred = clf.predict(sc.transform(data.features(rows)))
    errors += sum(1 for t, p in zip(data.labels(rows), pred) if t != p)
    points += len(rows)
print("committed model on 50 fresh test sets: %d errors in %d points" % (errors, points))
