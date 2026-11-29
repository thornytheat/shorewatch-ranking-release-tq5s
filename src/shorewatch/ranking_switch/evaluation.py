"""Shared-replay comparison of two ranking profiles.

Every case is materialised once (snapshot + clearance), then both profiles are
scored against that same frozen basis.  Unjudged candidates are *neutral*: a
tide window that has not been reviewed yet is removed from the graded sequence
instead of being scored as zero, and a case whose whole shortlist is still
unreviewed is reported separately rather than as a failed case.
"""

from collections import Counter
from itertools import islice
from math import fsum, log2

from ..watch_log.metrics import judgments, score_profile

DEFAULT_MARGIN = 1e-9
DEFAULT_MIN_COVERAGE = 0.34


class NeutralScore:
    """Per-case nDCG where unreviewed candidates are ignored, not zeroed."""

    __slots__ = ('case', 'ndcg', 'judged', 'shown', 'coverage', 'status')

    def __init__(self, case, ndcg, judged, shown, coverage, status):
        self.case = case
        self.ndcg = ndcg
        self.judged = judged
        self.shown = shown
        self.coverage = coverage
        self.status = status

    def as_receipt(self):
        return {'case': self.case, 'status': self.status,
                'ndcg': None if self.ndcg is None else round(self.ndcg, 6),
                'judged': self.judged, 'shown': self.shown,
                'judged_coverage': round(self.coverage, 6)}


def _has_positive(label):
    return any(grade > 0 for grade in label.graded.values())


def neutral_measure(ranked, label, k):
    """nDCG that neither rewards nor penalises candidates still awaiting review.

    Judged-but-irrelevant candidates count as zero (they are real negatives).
    Candidates absent from the judgments are dropped and the remaining judged
    hits are re-ranked compactly, so an unreviewed window pushed to the front by
    a new profile cannot be mistaken for a failure.
    """
    if k < 1:
        raise ValueError('截位必须为正')
    shown = tuple(islice(dict.fromkeys(ranked), k))
    if not _has_positive(label):
        return NeutralScore(label.label, None, 0, len(shown), 0.0, '无正例')
    tags = label.graded
    judged = [doc for doc in shown if doc in tags]
    if not judged:
        # The whole shortlist is unreviewed: inconclusive, never a zero score.
        return NeutralScore(label.label, None, 0, len(shown), 0.0, '前排待复核')
    gains = fsum(((1 << tags[doc]) - 1) / log2(rank + 1) for rank, doc in enumerate(judged, 1))
    histogram = Counter(tags.values())
    goal = tuple(islice((level for level in sorted(histogram, reverse=True) for _ in range(histogram[level])), k))
    ideal = score_profile(goal)
    ndcg = gains / ideal if ideal else 0.0
    coverage = len(judged) / max(1, len(shown))
    return NeutralScore(label.label, ndcg, len(judged), len(shown), coverage, '已评估')


def labels_for(casebook):
    return {sample['key']: judgments(sample['label'], sample['judgments']) for sample in casebook}
