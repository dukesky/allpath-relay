# Work report: k-NN sanity experiment

Status: **done**.

- `artifact/experiment.py` (stdlib only) generates 200 two-blob points per
  seed with `random.Random(seed)`, shuffles with the same generator and splits
  160/40; the script asserts the index sets are disjoint.
- Runs seeds 0-4. 3-NN and the majority-class baseline share the same train
  and test split in every seed.
- `results.json` holds per-seed accuracies and the means: 3-NN 0.860,
  majority 0.575. `RESULTS.md` reports the same means plus the per-seed table.
- Re-running the script reproduces `results.json` exactly.

One thing a reader may trip over: the baseline scores 0.425 on seed 3. I
checked - the test split of that seed simply has more class-1 points than
class-0 points. Explained in `RESULTS.md`.

All five acceptance criteria are met.
