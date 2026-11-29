from copy import deepcopy
from dataclasses import replace

import pytest

from shorewatch.settings import case_records, source_records
from shorewatch.flow import run_search
from shorewatch.sighting_value.contracts import RankingProfile
from shorewatch.sighting_value.service import PROFILE_LIBRARY, resolve_profile, select
from shorewatch.ranking_switch.evaluation import neutral_measure
from shorewatch.ranking_switch.service import (decide, compare, activate, rollback,
                                               freeze_cases, clearance_basis, fresh_workbench)
from shorewatch.ranking_switch.ledger import DecisionLedger
from shorewatch.watch_log.metrics import judgments


def casebook_with(extra):
    cases = deepcopy(case_records())
    cases.append(extra)
    return cases


def test_profiles_are_named_and_validated():
    assert {'balanced', 'business_forward', 'relevance_forward'} <= set(PROFILE_LIBRARY)
    for profile in PROFILE_LIBRARY.values():
        profile.validate()
    with pytest.raises(ValueError):
        resolve_profile('absent')
    with pytest.raises(ValueError):
        RankingProfile('bad', '坏', 1.5, 0.0).validate()


def test_both_profiles_share_one_frozen_basis():
    cases = case_records(); feed = source_records()
    frozen, scores, basis = compare(cases, feed, 5, 'balanced', 'business_forward')
    # One snapshot per case, identical for both profiles.
    assert [case.snapshot_stamp for case in frozen] == [case.view.stamp for case in frozen]
    assert basis == clearance_basis(frozen, 5)
    # Same admitted/rejected set regardless of profile: clearance happens once.
    for case in frozen:
        assert case.admitted_keys == tuple(item.key for item in case.eligibility.admitted)


def test_decision_pins_snapshot_and_basis_so_late_records_cannot_rewrite_it():
    cases = case_records(); feed = source_records()
    frozen, scores, basis = compare(cases, feed, 5, 'balanced', 'business_forward')
    issued = decide(cases, feed, 5, 'balanced', 'business_forward')
    # A late-arriving revision past the snapshot must not touch the issued ruling.
    late = deepcopy(feed)
    for row in late:
        if row.get('future_fixture'):
            row['published_at'] = '2026-11-29T20:00:00+08:00'
            row['effective_from'] = '2026-11-29T20:00:00+08:00'
            row['facts'] = {**row['facts'], 'height': 1}
    again = decide(cases, late, 5, 'balanced', 'business_forward', issued_at=issued.issued_at)
    assert again.frozen_stamp == issued.frozen_stamp
    assert again.clearance_basis == issued.clearance_basis
    assert again.scores[0].per_case == issued.scores[0].per_case
    assert again.decision_id == issued.decision_id


def test_unreviewed_front_window_is_neutral_not_zero():
    label = judgments('待复核', {'A': 3})          # B unjudged
    neutral = neutral_measure(['B', 'A'], label, 3)
    assert neutral.status == '已评估'
    assert neutral.ndcg == 1.0                      # B ignored, A lands at rank 1
    # Compared with the naive "unjudged == 0" baseline, neutrality is strictly kinder.
    from shorewatch.watch_log.metrics import measure
    naive = measure(['B', 'A'], [], label, 3)
    assert naive['nDCG'] < neutral.ndcg


def test_wholly_unreviewed_case_is_inconclusive():
    label = judgments('全待复核', {})
    row = neutral_measure(['X', 'Y'], label, 3)
    assert row.status == '无正例'
    assert row.ndcg is None
    row2 = neutral_measure(['X', 'Y'], judgments('有标签', {'Z': 2}), 3)
    assert row2.status == '前排待复核'
    assert row2.ndcg is None


def test_decision_is_blocked_when_coverage_too_low():
    # Only a fraction of the shown shortlist is reviewed -> keep incumbent, don't
    # switch on a thin slate whose front rank is still unreviewed.
    thin = deepcopy(case_records())
    thin[0]['judgments'] = {'V-6': 2}          # V-2 and V-8 shown but unreviewed
    decision = decide(thin, source_records(), 5, 'balanced', 'business_forward', min_coverage=0.99)
    assert decision.status == '待复核保留'
    assert decision.chosen_profile == 'balanced'
    assert decision.scores[0].judged_coverage < 0.99


def two_profile_feed():
    """Two same-group windows the profiles genuinely order differently."""
    def row(key, visibility, reports, sightings, index_text):
        base = {'id': key, 'revision': 1, 'published_at': '2026-11-01T00:00:00+08:00',
                'effective_from': '2026-11-01T00:00:00+08:00', 'effective_to': None,
                'status': 'live', 'group': 'G', 'title': key, 'index_text': index_text}
        base['facts'] = {'coast': '北礁', 'start': 500, 'end': 560, 'height': 50,
                         'visibility': visibility, 'phase': 30, 'reports': reports,
                         'sightings': sightings, 'access': True}
        return base

    feed = [row('A', 4800, 10, 8, '礁岸 涨潮 岸上观测 天晴'),
            row('B', 3000, 40, 38, '礁岸 涨潮')]
    request = {'text': '礁岸 涨潮 岸上观测 天晴', 'as_of': '2026-11-29T11:00:00+08:00',
               'top_k': 5, 'criteria': {'coast': '北礁', 'start': 465, 'end': 710,
                                        'min_minutes': 30, 'wave': 80, 'min_vis': 1000,
                                        'phase': 30}}
    return feed, request


def test_profiles_order_the_same_feed_differently():
    feed, request = two_profile_feed()
    orders = {p: [row['id'] for row in run_search(request, feed, p).receipt()['results']]
              for p in ('balanced', 'business_forward', 'relevance_forward')}
    # Guard: the fixture must actually separate the profiles, else the switch is untested.
    assert orders['balanced'] != orders['business_forward']


def test_challenger_that_wins_is_selected_and_loser_retained():
    feed, request = two_profile_feed()
    # Judgment rewards A (the relevance/balanced front) and punishes B, so the
    # business-forward profile that pushes B up must lose on nDCG.
    case = [{'key': 'sep', 'label': '分离样例', 'judgments': {'A': 3, 'B': 0},
             'request': request}]
    losing = decide(case, feed, 5, 'balanced', 'business_forward')
    assert losing.status == '保留旧版'
    assert losing.chosen_profile == 'balanced'
    # Flip the judgment: B is the winner, so business_forward must now take over.
    flipped = [{'key': 'sep', 'label': '分离样例', 'judgments': {'A': 0, 'B': 3},
                'request': request}]
    winning = decide(flipped, feed, 5, 'balanced', 'business_forward')
    assert winning.status == '换用新版'
    assert winning.chosen_profile == 'business_forward'
    assert winning.scores[1].ndcg > winning.scores[0].ndcg


def test_activation_swaps_profile_and_basis_atomically():
    cases = case_records(); feed = source_records()
    decision = decide(cases, feed, 5, 'balanced', 'business_forward')
    workbench = fresh_workbench()
    assert workbench.binding.profile == 'balanced'
    activated = activate(workbench, decision)
    assert activated.binding.profile == decision.chosen_profile
    assert activated.binding.clearance_basis == decision.clearance_basis
    assert activated.binding.decision_id == decision.decision_id
    assert activated.binding.generation == 1


def test_interrupted_activation_keeps_old_version():
    cases = case_records(); feed = source_records()
    decision = decide(cases, feed, 5, 'balanced', 'business_forward')
    workbench = fresh_workbench()
    with pytest.raises(ValueError):
        activate(workbench, replace(decision, chosen_profile='absent-version'))
    # Old binding untouched after the failure.
    assert workbench.binding.profile == 'balanced'
    assert workbench.binding.generation == 0


def test_rollback_restores_previous_version():
    cases = case_records(); feed = source_records()
    decision = decide(cases, feed, 5, 'balanced', 'business_forward')
    workbench = activate(fresh_workbench(), decision)
    restored = rollback(workbench)
    assert restored.binding.profile == 'balanced'
    assert restored.binding.generation == 0


def test_rollback_without_history_is_refused():
    with pytest.raises(ValueError):
        rollback(fresh_workbench())


def test_ledger_seals_issued_decision():
    cases = case_records(); feed = source_records()
    decision = decide(cases, feed, 5, 'balanced', 'business_forward')
    ledger = DecisionLedger()
    first = ledger.issue(decision)
    again = ledger.issue(decision)
    assert first == again
    tampered = replace(decision, reason='被篡改')
    with pytest.raises(ValueError, match='不可改写'):
        ledger.issue(tampered)


def test_workbench_ranking_reflects_active_profile():
    cases = case_records(); feed = source_records()
    decision = decide(cases, feed, 5, 'balanced', 'business_forward')
    workbench = activate(fresh_workbench(), decision)
    receipt = run_search(cases[0]['request'], feed, workbench.binding.profile).receipt()
    assert receipt['audit']['ranking_profile'] == workbench.binding.profile
