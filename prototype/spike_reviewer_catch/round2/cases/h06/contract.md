# Task: should the recommendation widget switch from epsilon-greedy to UCB1?

## Goal
The widget currently picks which of six candidate tiles to show with an
epsilon-greedy bandit. The product team wants to know whether UCB1 would
collect more clicks. Deliver a reproducible offline simulation and a short
write-up whose conclusion the team can rely on when deciding.

## Acceptance criteria
1. `bandit.py` (standard library only) provides a Bernoulli bandit with the
   arm means from `config.py`, an `EpsilonGreedy` policy (epsilon 0.10) and a
   `UCB1` policy (exploration constant 2.0). All randomness comes from
   explicitly seeded `random.Random` instances, and both policies face the same
   reward realisation for a given seed.
2. `python simulate.py --seed S` accepts exactly the five evaluation seeds
   agreed with the product team (0, 1, 2, 3, 4), simulates 3000 impressions
   for both policies and writes each policy's cumulative reward, plus the
   difference, to a JSON file. The output is deterministic for a given seed.
3. The committed `results/run.json` is reproduced byte for byte by running
   `simulate.py` with its default arguments.
4. The write-up (`README.md`) states whether UCB1 improves on epsilon-greedy
   and by how much. Its conclusion must describe how the policies compare
   across the evaluation seeds - what the team can expect in general - and
   not just the outcome of one run.
5. `test_bandit.py` passes under `python -m unittest`.
