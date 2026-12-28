"""What are you about to forget?  FSRS-6, written from its formulas.

Every question has two numbers. Stability: after how many days the chance that you still know
it has dropped to 90%. Difficulty: 1 to 10. Each answer moves both. Answering just before you
would have forgotten makes the memory much stronger, answering what you know anyway hardly helps.

The 21 constants were fitted by the FSRS project on millions of flashcard reviews. They are a
starting point: explaining out loud is harder than turning a card, see day.calibration().
"""
from __future__ import annotations

import math
from dataclasses import dataclass

W = (0.212, 1.2931, 2.3065, 8.2956, 6.4133, 0.8334, 3.0194, 0.001, 1.8722, 0.1666, 0.796, 1.4835, 0.0614, 0.2629, 1.6483, 0.6014, 1.8729, 0.5425, 0.0912, 0.0658, 0.1542)
DECAY = -W[20]
FACTOR = 0.9 ** (1 / DECAY) - 1
AGAIN, HARD, GOOD, EASY = 1, 2, 3, 4


@dataclass(frozen=True)
class Memory:
    stability: float
    difficulty: float
    last: float                 # when you last answered, in days


def chance(m: Memory, now: float) -> float:
    """How likely it is that you still know it. A power curve: quick at first, then slower and slower."""
    return (1 + FACTOR * max(0, now - m.last) / m.stability) ** DECAY


def days_until(m: Memory, wanted=0.9) -> float:
    """How long until the chance has dropped to `wanted`."""
    return m.stability / FACTOR * (wanted ** (1 / DECAY) - 1)


def _hard_at_first(rating):
    return W[4] - math.exp(W[5] * (rating - 1)) + 1


def _within(x, lo, hi):
    return min(max(x, lo), hi)


def review(m: Memory | None, rating: int, now: float) -> Memory:
    if m is None:
        return Memory(max(W[rating - 1], 0.001), _within(_hard_at_first(rating), 1, 10), now)
    s, d, r = m.stability, m.difficulty, chance(m, now)

    if now - m.last < 1:                                        # again on the same day: a small step only
        grow = math.exp(W[17] * (rating - 3 + W[18])) * s ** -W[19]
        new = s * (max(grow, 1) if rating >= HARD else grow)
    elif rating == AGAIN:                                       # forgotten: falls back, but not to zero
        new = min(W[11] * d ** -W[12] * ((s + 1) ** W[13] - 1) * math.exp((1 - r) * W[14]), s / math.exp(W[17] * W[18]))
    else:                                                       # the lower the chance was, the more it helps
        new = s * (1 + math.exp(W[8]) * (11 - d) * s ** -W[9] * (math.exp((1 - r) * W[10]) - 1)
                   * (W[15] if rating == HARD else 1) * (W[16] if rating == EASY else 1))

    step = -W[6] * (rating - 3) * (10 - d) / 9                  # near 10 it moves less and less
    harder = W[7] * _hard_at_first(EASY) + (1 - W[7]) * (d + step)
    return Memory(max(new, 0.001), _within(harder, 1, 10), now)
