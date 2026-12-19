"""Simulation settings agreed with the product team."""

# Click-through probabilities of the candidate widgets (one arm each).
ARM_MEANS = (0.04, 0.05, 0.06, 0.07, 0.08, 0.12)

# Number of impressions simulated per run (roughly one day of traffic).
HORIZON = 3000

# Evaluation seeds.  simulate.py accepts exactly these.
SUPPORTED_SEEDS = (0, 1, 2, 3, 4)
DEFAULT_SEED = 2

# Policies under comparison.
EPSILON = 0.10          # incumbent: epsilon-greedy
UCB_EXPLORATION = 2.0   # candidate: UCB1 with the textbook constant

DEFAULT_OUTPUT = "results/run.json"
