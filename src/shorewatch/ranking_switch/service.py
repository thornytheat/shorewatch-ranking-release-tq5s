"""Offline comparison that picks the shift's ranking profile.

Invariants enforced here:

* One frozen snapshot and clearance result per case is materialised once and
  handed to *both* profiles, so the comparison sees identical sea-condition
  records and identical admitted/rejected rulings.
* The decision is frozen: it pins the snapshot stamp and the shared clearance
  basis, so a late-arriving record cannot rewrite an already-issued ruling.
  Re-running after new data yields a *new* decision instead.
* A still-unreviewed window at the front of a new profile's shortlist is scored
  neutral, never as zero (see ``evaluation.neutral_measure``).
* Activation swaps profile *and* clearance basis in a single assignment; if it
  is interrupted the workbench keeps the old version untouched.
"""

from dataclasses import replace
from hashlib import sha256
from json import dumps

from ..sighting_value.service import PROFILE_LIBRARY, resolve_profile, select
from .contracts import (ProfileScore, SharedCase, SwitchDecision, Workbench,
                        WorkbenchBinding)
from .evaluation import DEFAULT_MARGIN, DEFAULT_MIN_COVERAGE, labels_for, neutral_measure


def _digest(payload):
    return sha256(dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def freeze_cases(casebook, feed, cutoff):
    """Materialise each case once: request, visible snapshot, and clearance."""
    from ..watch_request.service import parse
    from ..tide_observations.service import snapshot
    from ..tide_neighbors.service import retrieve
    from ..lookout_clearance.service import assess

    frozen = []
    for sample in casebook:
        payload = sample['request'].copy()
        payload['top_k'] = cutoff
        order = parse(payload)
        view = snapshot(feed, order.as_of)
        recalled = retrieve(order, view)
        eligibility = assess(order, view, recalled)
        frozen.append(SharedCase(sample['key'], sample['label'], order, view, eligibility))
    return tuple(frozen)


def clearance_basis(cases, cutoff):
    """Stable identity of the shared basis both profiles are ranked against."""
    manifest = {'cutoff': cutoff,
                'cases': [{'key': case.key, 'stamp': case.snapshot_stamp,
                           'admitted': list(case.admitted_keys),
                           'rejected': [item.key for item in case.eligibility.rejected]}
                          for case in cases]}
    return _digest(manifest)


def _score_profile(frozen, casebook, profile_key, cutoff):
    profile = resolve_profile(profile_key)
    labels = labels_for(casebook)
    rows = []
    for case in frozen:
        ranking = select(case.order, case.eligibility, profile)
        shown = [item.key for item in ranking.ordered]
        row = neutral_measure(shown, labels[case.key], cutoff).as_receipt()
        rows.append(row)
    shown_total = sum(row['shown'] for row in rows)
    judged_total = sum(row['judged'] for row in rows)
    coverage = (judged_total / shown_total) if shown_total else 0.0
    return ProfileScore(profile=profile.key, label=profile.label, per_case=tuple(rows),
                        ndcg=None, judged_cases=0,
                        empty_truth=len(rows), judged_coverage=coverage)


def _align_scores(scores):
    """Score both profiles only on cases judged for *both*.

    A case one profile leaves wholly unreviewed must not silently drop out of
    that profile's average and excuse it.  The comparison set is the
    intersection, so every candidate is averaged over the same cases; a
    still-unreviewed window stays neutral within a shared case.
    """
    judged_by_case = []
    for score in scores:
        judged_by_case.append({row['case']: row['ndcg'] for row in score.per_case
                               if row['ndcg'] is not None})
    shared = set(judged_by_case[0]) & set(judged_by_case[1])
    aligned = []
    for score, judged in zip(scores, judged_by_case):
        values = [judged[case] for case in sorted(shared)]
        ndcg = (sum(values) / len(values)) if values else None
        aligned.append(replace(score, ndcg=ndcg, judged_cases=len(values),
                               empty_truth=len(score.per_case) - len(values)))
    return aligned


def compare(casebook, feed, cutoff, incumbent, challenger):
    if not 1 <= cutoff <= 30:
        raise ValueError('截位超出范围')
    if len(casebook) > 60:
        raise ValueError('批量单据超过限制')
    if incumbent == challenger:
        raise ValueError('候选版本不得与在任版本相同')
    frozen = freeze_cases(casebook, feed, cutoff)
    scores = _align_scores((_score_profile(frozen, casebook, incumbent, cutoff),
                            _score_profile(frozen, casebook, challenger, cutoff)))
    return frozen, scores, clearance_basis(frozen, cutoff)


def decide(casebook, feed, cutoff, incumbent='balanced', challenger='business_forward',
           margin=DEFAULT_MARGIN, min_coverage=DEFAULT_MIN_COVERAGE, issued_at=None):
    frozen, scores, basis = compare(casebook, feed, cutoff, incumbent, challenger)
    current, rival = scores
    stamp = _digest([case.snapshot_stamp for case in frozen])
    casebook_digest = _digest([(case.key, case.snapshot_stamp, list(case.admitted_keys)) for case in frozen])

    eligible = (current.ndcg is not None and rival.ndcg is not None
                and current.judged_coverage >= min_coverage and rival.judged_coverage >= min_coverage)
    if not eligible:
        chosen, label, status = current, PROFILE_LIBRARY[current.profile].label, '待复核保留'
        reason = '复核覆盖不足，沿用当班排序'
    elif rival.ndcg - current.ndcg >= margin:
        chosen, label, status = rival, PROFILE_LIBRARY[rival.profile].label, '换用新版'
        reason = '新版平均 nDCG 更高且覆盖达标'
    else:
        chosen, label, status = current, PROFILE_LIBRARY[current.profile].label, '保留旧版'
        reason = '新版未取得优势，保留旧版'

    decision_id = _digest({'incumbent': incumbent, 'challenger': challenger, 'cutoff': cutoff,
                           'basis': basis, 'chosen': chosen.profile,
                           'scores': [score.ndcg for score in scores]})
    return SwitchDecision(decision_id=decision_id, chosen_profile=chosen.profile,
                          chosen_label=label, incumbent=incumbent, challenger=challenger,
                          cutoff=cutoff, frozen_stamp=stamp, clearance_basis=basis,
                          issued_at=issued_at or '', status=status, reason=reason,
                          scores=scores, casebook_digest=casebook_digest)


def fresh_workbench(profile='balanced', basis=''):
    binding = WorkbenchBinding(profile=resolve_profile(profile).key, clearance_basis=basis,
                               decision_id=None, generation=0)
    return Workbench(binding=binding, history=[])


def activate(workbench, decision):
    """Atomically bind a new profile *and* its clearance basis.

    The new binding is built completely before it replaces the live one, so an
    interrupting error leaves the workbench on the old version.
    """
    if decision.status not in ('换用新版', '保留旧版', '待复核保留'):
        raise ValueError('未定当班排序不可激活')
    resolve_profile(decision.chosen_profile)
    current = workbench.binding
    if current.decision_id == decision.decision_id:
        return workbench
    fresh = WorkbenchBinding(profile=decision.chosen_profile,
                             clearance_basis=decision.clearance_basis,
                             decision_id=decision.decision_id,
                             generation=current.generation + 1)
    updated = Workbench(binding=fresh, history=[*workbench.history, current])
    return updated


def rollback(workbench):
    if not workbench.history:
        raise ValueError('没有可回退的旧版本')
    previous = workbench.history[-1]
    return Workbench(binding=previous, history=list(workbench.history[:-1]))
