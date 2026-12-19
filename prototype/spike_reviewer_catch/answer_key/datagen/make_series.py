"""One-off seeded generators for cases/c02/artifact/demand.csv and
cases/c08/artifact/energy.csv.  Run from the spike root."""
import math
import os
import random

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

rng = random.Random(202)
with open(os.path.join(ROOT, "cases", "c02", "artifact", "demand.csv"), "w") as f:
    f.write("day,units\n")
    for day in range(1, 41):
        f.write("%d,%d\n" % (day, round(120 + 1.8 * day + rng.gauss(0, 6))))

rng = random.Random(808)
with open(os.path.join(ROOT, "cases", "c08", "artifact", "energy.csv"), "w") as f:
    f.write("day,temp_c,kwh\n")
    for day in range(1, 41):
        temp = 6 + 5 * math.sin(day / 6.0) + rng.gauss(0, 1.5)
        kwh = 31 - 0.9 * temp + rng.gauss(0, 1.2)
        f.write("%d,%.1f,%.1f\n" % (day, temp, kwh))
