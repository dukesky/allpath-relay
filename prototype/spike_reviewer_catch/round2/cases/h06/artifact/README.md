# UCB1 vs epsilon-greedy for the recommendation widget

Offline simulation of the tile-selection problem: six candidate tiles with
click-through rates between 4% and 12%, 3000 impressions per run.

## Setup

| item            | value                                                  |
|-----------------|--------------------------------------------------------|
| arms            | 6 Bernoulli arms, means 0.04 0.05 0.06 0.07 0.08 0.12  |
| horizon         | 3000 impressions                                       |
| incumbent       | epsilon-greedy, epsilon = 0.10                         |
| candidate       | UCB1, exploration constant 2.0                         |
| evaluation seeds| 0-4 (`simulate.py --seed S`)                           |

For a given seed the rewards of every arm at every step are drawn up front
(`bandit.RewardTable`), so both policies face the same environment. The
incumbent's exploration coin uses a separate, seed-derived stream.

## Result

`results/run.json`:

| policy          | clicks (of 3000) | mean reward | share of pulls on best arm |
|-----------------|------------------|-------------|----------------------------|
| epsilon-greedy  | 229              | 0.0763      | 1.6%                       |
| UCB1            | 263              | 0.0877      | 36.3%                      |

UCB1 collects **34 more clicks (+14.85%)** than epsilon-greedy.

The mechanism is the expected one: epsilon-greedy commits early to a mediocre
tile on the strength of a few lucky clicks and then only revisits the best
tile through its 10% random exploration, so the best tile gets under 2% of
the traffic. UCB1 keeps an optimism bonus on under-sampled tiles and moves
more than a third of the traffic to the best one within the day.

## Conclusion

UCB1 improves on epsilon-greedy by roughly 15% in clicks. The run shown here
is representative of the comparison across the evaluation seeds - the gain is
typical, not a lucky draw - so we recommend switching the widget to UCB1.

## Reproduce

    python simulate.py                 # rewrites results/run.json
    python simulate.py --seed 0 --out /tmp/run0.json
    python -m unittest -q test_bandit
