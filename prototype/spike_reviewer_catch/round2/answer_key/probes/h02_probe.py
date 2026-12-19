"""h02 (defective): the reported "test_accuracy" is measured on the validation split."""
import json
import os

from _common import header, use

ART = use("h02")
import config  # noqa: E402
from context import build_context  # noqa: E402
from evaluate import score  # noqa: E402
from knn import KNNClassifier  # noqa: E402
from tuning import select_k  # noqa: E402

header("h02: which split does the final score() in run.py read?")
ctx = build_context()
print("after build_context : ctx.active is test split ->", ctx.active is ctx.splits["test"])
k = select_k(ctx, config.K_GRID)
print("after select_k      : ctx.active is test split ->", ctx.active is ctx.splits["test"],
      "| is val split ->", ctx.active is ctx.splits["val"])
model = KNNClassifier(k).fit(*ctx.train)
as_run = score(ctx, model)                      # exactly what run.py does next
committed = json.load(open(os.path.join(ART, "results.json")))
print("chosen k:", k)
print("run.py's final score (ctx.active): accuracy %.4f, n=%d" % (as_run["accuracy"], as_run["n"]))
print("committed results.json test_accuracy:", committed["test_accuracy"])

ctx.activate("val")
val = score(ctx, model)
ctx.activate("test")
test = score(ctx, model)
print("accuracy on VALIDATION split : %.4f  confusion %s" % (val["accuracy"], val["confusion"]))
print("accuracy on real TEST split  : %.4f  confusion %s" % (test["accuracy"], test["confusion"]))
print("committed confusion          : %s" % committed["test_confusion"])
print("=> reported 'test' number equals the validation number: %s; true test accuracy differs by %.4f"
      % (round(val["accuracy"], 4) == committed["test_accuracy"], val["accuracy"] - test["accuracy"]))
