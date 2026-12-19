"""Settings for the two-blob calibration run."""

# --- data -------------------------------------------------------------------
TRAIN_SEED = 101
TEST_SEED = 202
N_TRAIN = 400
N_TEST = 200
CENTRES = {0: (-4.0, -4.0), 1: (4.0, 4.0)}
SIGMA = 1.0

# --- training ---------------------------------------------------------------
LEARNING_RATE = 0.5
EPOCHS = 200

# --- output -----------------------------------------------------------------
RESULTS_FILE = "results.json"
