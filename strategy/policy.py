"""Classroom approval: lower scores pass, and equal scores move together."""
from dataclasses import asdict, dataclass
from itertools import groupby
from math import isfinite
from typing import Iterable


@dataclass(frozen=True)
class Classroom:
    pass_bad_cost: int = 10
    reject_good_cost: int = 1
    cap_numerator: int = 4
    cap_denominator: int = 5

    def feasible(self, passed: int, n: int) -> bool:
        return passed * self.cap_denominator <= n * self.cap_numerator


@dataclass(frozen=True)
class Outcome:
    threshold: float
    pass_good: int
    pass_bad: int
    reject_good: int
    reject_bad: int
    cost: int
    feasible: bool

    @property
    def passed(self) -> int:
        return self.pass_good + self.pass_bad

    @property
    def n(self) -> int:
        return self.passed + self.reject_good + self.reject_bad

    @property
    def rate(self) -> float | None:
        return self.passed / self.n if self.n else None

    @property
    def bad_rate(self) -> float | None:
        return self.pass_bad / self.passed if self.passed else None

    def record(self) -> dict:
        return dict(asdict(self), n=self.n, passed=self.passed, rate=self.rate, bad_rate=self.bad_rate)


@dataclass(frozen=True)
class Sweep:
    rows: list[Outcome]
    recommended: Outcome


def _pairs(scores: Iterable[float], labels: Iterable[int]) -> list[tuple[float, int]]:
    pairs = []
    for s, y in zip(scores, labels, strict=True):
        if not isfinite(s) or not 0 <= s <= 1 or y not in (0, 1):
            raise ValueError("Expected finite risks in [0, 1] and binary labels")
        pairs.append((float(s), int(y)))
    return pairs


def _outcome(cut: float, n: int, bad: int, passed: int, pass_bad: int, terms: Classroom) -> Outcome:
    pass_good = passed - pass_bad
    reject_good = n - bad - pass_good
    cost = pass_bad * terms.pass_bad_cost + reject_good * terms.reject_good_cost
    return Outcome(cut, pass_good, pass_bad, reject_good, bad - pass_bad, cost, terms.feasible(passed, n))


def evaluate(scores: Iterable[float], labels: Iterable[int], threshold: float, terms: Classroom) -> Outcome:
    pairs = _pairs(scores, labels)
    accepted = [y for s, y in pairs if s <= threshold]
    return _outcome(threshold, len(pairs), sum(y for _, y in pairs), len(accepted), sum(accepted), terms)


def candidates(scores: Iterable[float], labels: Iterable[int], terms: Classroom) -> Sweep:
    pairs = sorted(_pairs(scores, labels))
    if not pairs:
        raise ValueError("A threshold sweep requires validation scores")
    n, bad = len(pairs), sum(y for _, y in pairs)
    rows = [_outcome(-1, n, bad, 0, 0, terms)]
    passed = pass_bad = 0
    for score, tied in groupby(pairs, key=lambda pair: pair[0]):
        group = list(tied)
        passed += len(group)
        pass_bad += sum(y for _, y in group)
        rows.append(_outcome(score, n, bad, passed, pass_bad, terms))
    best = min((row for row in rows if row.feasible), key=lambda row: (row.cost, -row.passed))
    return Sweep(rows, best)
