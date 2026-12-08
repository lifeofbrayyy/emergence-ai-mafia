"""Resolve one complete, simultaneous daytime ballot."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Vote:
    voter_id: str
    target_id: str | None  # None means an explicit abstention.


@dataclass(frozen=True, slots=True)
class VoteResult:
    votes: tuple[Vote, ...]
    counts: tuple[tuple[str, int], ...]
    abstentions: int
    eliminated_id: str | None
    runoff_candidates: tuple[str, ...]
    was_runoff: bool


def tally(
    votes: Sequence[Vote],
    living: frozenset[str],
    runoff: tuple[str, ...] = (),
) -> VoteResult:
    if not living:
        raise ValueError("Voting requires living players.")
    eligible = frozenset(runoff) if runoff else living
    if not eligible <= living:
        raise ValueError("Runoff candidates must still be alive.")
    ballots = tuple(votes)
    seen: set[str] = set()
    counts: Counter[str] = Counter()
    for vote in ballots:
        voter, target = vote.voter_id, vote.target_id
        if not isinstance(voter, str) or voter not in living or voter in seen:
            raise ValueError(f"Invalid or duplicate voter {voter!r}")
        seen.add(voter)
        if target is None:
            continue
        if not isinstance(target, str) or target not in eligible or target == voter:
            raise ValueError(f"Illegal target {target!r} for {voter}")
        counts[target] += 1
    if seen != living:
        raise ValueError(f"Missing ballots for {sorted(living - seen)}")
    high = max(counts.values(), default=0)
    leaders = tuple(sorted(pid for pid, n in counts.items() if n == high))
    return VoteResult(
        votes=tuple(sorted(ballots, key=lambda vote: vote.voter_id)),
        counts=tuple(sorted(counts.items())),
        abstentions=len(ballots) - sum(counts.values()),
        eliminated_id=leaders[0] if len(leaders) == 1 else None,
        runoff_candidates=leaders if len(leaders) > 1 and not runoff else (),
        was_runoff=bool(runoff),
    )
