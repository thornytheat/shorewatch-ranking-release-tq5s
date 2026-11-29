# 业务模块与边界测试

领域 `AI/ML` · 子方向 `搜索与推荐`。

## 功能模块

| 编号 | 业务子包 | 职责 | 核心文件 | 测试 |
|---|---|---|---|---|
| M1 | watch_request | 巡测排班单约束与归一化 | `src/shorewatch/watch_request/parsing.py` | `tests/test_watch_request.py` |
| M2 | tide_observations | 按查询时间重建版本与隔离脏行 | `src/shorewatch/tide_observations/mapping.py` | `tests/test_tide_observations.py` |
| M3 | tide_neighbors | 关键词和业务结构多路检索 | `src/shorewatch/tide_neighbors/matching.py` | `tests/test_tide_neighbors.py` |
| M4 | lookout_clearance | 业务硬约束与裁决理由 | `src/shorewatch/lookout_clearance/rules.py` | `tests/test_lookout_clearance.py` |
| M5 | sighting_value | 业务价值重排和结果摘要 | `src/shorewatch/sighting_value/scoring.py` | `tests/test_sighting_value.py` |
| M6 | watch_log | 批内守恒、基线对比与结果复核 | `src/shorewatch/watch_log/metrics.py` | `tests/test_watch_log.py` |
| M7 | ranking_switch | 两版同基离线对比、冻结换版决定、原子生效与回退 | `src/shorewatch/ranking_switch/service.py` | `tests/test_ranking_switch.py` |

## 风险与验证

| 编号 | 业务风险 | 处理位置 | 测试 |
|---|---|---|---|
| TRAP-45 | 全角、组合字符使查询证据偏移 | `src/shorewatch/watch_request/parsing.py` | `tests/test_watch_request.py::test_original_offsets` |
| TRAP-42 | 未来版本污染索引 | `src/shorewatch/tide_neighbors/matching.py` | `tests/test_tide_neighbors.py::test_session_uses_historical_index` |
| TRAP-25 | 同一版本冲突时任取一条 | `src/shorewatch/tide_observations/mapping.py` | `tests/test_tide_observations.py::test_conflicting_revisions_are_isolated` |
| TRAP-23 | 生效窗口端点双算 | `src/shorewatch/tide_observations/mapping.py` | `tests/test_tide_observations.py::test_exact_effective_end_belongs_to_next_window` |
| TRAP-50 | 把关键词与业务原始得分直接相加 | `src/shorewatch/tide_neighbors/matching.py` | `tests/test_tide_neighbors.py::test_rank_fusion_is_scale_invariant` |
| TRAP-43 | 无正例单据评估除零 | `src/shorewatch/watch_log/metrics.py` | `tests/test_watch_log.py::test_empty_truth_kept_as_separate_slice` |
| TRAP-53 | 回放顺序改变单据得分 | `src/shorewatch/watch_log/metrics.py` | `tests/test_watch_log.py::test_batch_does_not_change_short_request` |
| TRAP-61 | 两套排序各用一份输入，比较失公 | `src/shorewatch/ranking_switch/service.py` | `tests/test_ranking_switch.py::test_both_profiles_share_one_frozen_basis` |
| TRAP-62 | 迟到记录改写已签发的换版决定 | `src/shorewatch/ranking_switch/service.py` | `tests/test_ranking_switch.py::test_decision_pins_snapshot_and_basis_so_late_records_cannot_rewrite_it` |
| TRAP-63 | 新版推到前排的未复核潮窗被按零分计 | `src/shorewatch/ranking_switch/evaluation.py` | `tests/test_ranking_switch.py::test_unreviewed_front_window_is_neutral_not_zero` |
| TRAP-64 | 换版只换推荐未换放行依据、激活中断留下半新版 | `src/shorewatch/ranking_switch/service.py` | `tests/test_ranking_switch.py::test_activation_swaps_profile_and_basis_atomically` |
