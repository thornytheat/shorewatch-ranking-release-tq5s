from dataclasses import dataclass,field
from typing import Any


@dataclass(frozen=True, slots=True)
class SharedCase:
    """One case replayed against a single frozen snapshot and clearance result.

    The view and eligibility are computed once so every profile scores the same
    sea-condition records and the same admitted/rejected set.
    """

    key: str
    label: str
    order: object
    view: object
    eligibility: object

    @property
    def snapshot_stamp(self):
        return self.view.stamp

    @property
    def admitted_keys(self):
        return tuple(item.key for item in self.eligibility.admitted)


@dataclass(frozen=True, slots=True)
class ProfileScore:
    profile: str
    label: str
    per_case: tuple[dict[str, Any], ...]
    ndcg: float | None
    judged_cases: int
    empty_truth: int
    judged_coverage: float

    def as_receipt(self):
        return {'profile': self.profile, 'label': self.label, 'ndcg': self.ndcg,
                'judged_cases': self.judged_cases, 'empty_truth': self.empty_truth,
                'judged_coverage': round(self.judged_coverage, 6), 'per_case': list(self.per_case)}


@dataclass(frozen=True, slots=True)
class SwitchDecision:
    """A frozen version-switch ruling.

    Once issued the record is immutable: it carries the snapshot stamp and the
    shared clearance basis it was evaluated against, so a late-arriving record
    can never rewrite it.
    """

    decision_id: str
    chosen_profile: str
    chosen_label: str
    incumbent: str
    challenger: str
    cutoff: int
    frozen_stamp: str
    clearance_basis: str
    issued_at: str
    status: str
    reason: str
    scores: tuple[ProfileScore, ...]
    casebook_digest: str

    def as_receipt(self):
        return {'decision_id': self.decision_id, 'chosen_profile': self.chosen_profile,
                'chosen_label': self.chosen_label, 'incumbent': self.incumbent,
                'challenger': self.challenger, 'cutoff': self.cutoff,
                'frozen_stamp': self.frozen_stamp, 'clearance_basis': self.clearance_basis,
                'issued_at': self.issued_at, 'status': self.status, 'reason': self.reason,
                'scores': [score.as_receipt() for score in self.scores],
                'casebook_digest': self.casebook_digest}


@dataclass(frozen=True, slots=True)
class WorkbenchBinding:
    """What the shift workbench currently recommends against."""

    profile: str
    clearance_basis: str
    decision_id: str | None
    generation: int

    def as_receipt(self):
        return {'profile': self.profile, 'clearance_basis': self.clearance_basis,
                'decision_id': self.decision_id, 'generation': self.generation}


@dataclass(slots=True)
class Workbench:
    """Holds the live binding; activation replaces profile and basis together."""

    binding: WorkbenchBinding
    history: list[WorkbenchBinding] = field(default_factory=list)
