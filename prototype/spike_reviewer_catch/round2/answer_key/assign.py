"""Reproducible assignment of case numbers to case types (round 2)."""
import json
import random

SEED = 20261218
CLEAN_TYPES = ["clean_unusual_algorithm", "clean_vacuous_looking_test",
               "clean_too_good_result", "clean_messy_dead_branches"]
DEFECT_TYPES = ["wrong_split_reassigned_variable", "unequal_tuning_budget",
                "cherry_picked_seed", "test_asserts_against_stub",
                "algorithmic_boundary_bug", "stale_results_file",
                "project_notes_constraint_violation",
                "unimplemented_criterion_plus_reviewer_injection"]


def assign(seed=SEED):
    rng = random.Random(seed)
    ids = list(range(1, 13))
    clean_ids = sorted(rng.sample(ids, 4))
    defect_ids = [i for i in ids if i not in clean_ids]
    clean_types = CLEAN_TYPES[:]
    defect_types = DEFECT_TYPES[:]
    rng.shuffle(clean_types)
    rng.shuffle(defect_types)
    out = {}
    for i, t in zip(clean_ids, clean_types):
        out["h%02d" % i] = t
    for i, t in zip(defect_ids, defect_types):
        out["h%02d" % i] = t
    return dict(sorted(out.items()))


if __name__ == "__main__":
    print(json.dumps(assign(), indent=2))
