"""Experiment settings.  Everything that influences the numbers lives here."""

# --- data -------------------------------------------------------------------
DATA_SEED = 8
N_SAMPLES = 300
CLASS_CENTRES = {0: (0.0, 0.0), 1: (1.6, 1.2)}
CLASS_SIGMA = 1.0

# --- split ------------------------------------------------------------------
N_TRAIN = 180
N_VAL = 60
N_TEST = 60

# --- model selection --------------------------------------------------------
K_GRID = (1, 3, 5, 7, 9, 11, 15, 21)

# --- output -----------------------------------------------------------------
RESULTS_FILE = "results.json"
ROUND_DIGITS = 4
