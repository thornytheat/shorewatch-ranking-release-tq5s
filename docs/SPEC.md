# 海岸观鲸志愿观测时段推荐的输入与排序

核对台账接入或结果异常时阅读。先固定 `as_of` 并运行主样例，再按候选 ID 核对台账条目和复核单。

## 查询单字段

`text` 保存自由检索文本，`as_of` 为必填带时区时间，`top_k` 为 1 至 30。下列字段放入 `criteria`。

| 字段 | 业务含义 | 类型 |
|---|---|---|
| `coast` | 海岸片区 | `text` |
| `start` | 值班开始分钟 | `int` |
| `end` | 值班结束分钟 | `int` |
| `min_minutes` | 最短观测分钟 | `int` |
| `wave` | 最大浪高厘米 | `int` |
| `min_vis` | 最低能见米 | `int` |
| `phase` | 目标潮相分钟 | `int` |

## 台账与有效版本

`sample_data/岸上观测海况台账.json` 中的记录包含 `id`、`revision`、`published_at`、`effective_from`、`effective_to`、`status`、`title`、`index_text`、`group` 和 `facts`。业务事实字段为 `coast`、`start`、`end`、`height`、`visibility`、`phase`、`reports`、`sightings`、`access`。

收录条件是快照时点已发布，且落在左闭右开的生效区间。区间内优先取修订号最大、发布时间最新的版本。同一修订和发布时间有冲突、或最新版本业务值不合法时隔离该标识。下架时不退回旧版。

## 召回与裁决

- 查询保留 NFKC 文本与原始字符区间映射。关键词通路与业务信号通路分别求秩，再使用平方根秩加权融合。各通路得分含义不同，合并以同一通路下的候选相对顺序为准。
- 潮相流动尺度、能见风浪、站点观测时段排序。具体筛选与排序证据见 `rejections[].evidence`、`results[].evidence`；所有失败原因同时保留。
- 纯关键词基线也使用同一套硬约束。批量评估使用人工 0–3 级标签，NDCG、召回和精确率仅对存在正例的单据求平均，无正例单独计数。

## 当班排序的离线换版

交班前由离线评估在两套排序版本之间定下当班用哪套；`rankings` 记录版本参数（`balanced` 平衡版、`business_forward` 业务前置版、`relevance_forward` 检索前置版），每份回执的 `audit.ranking_profile` 标明实际使用的版本。

- **同一份回放输入**：每张单据只重建一次快照与放行结果，两套版本对同一份海况记录、同一份 `admitted`/`rejected` 集合排序，比较的是排序本身而不是不同输入。
- **迟到记录不改写已签发决定**：决定回执冻结 `frozen_stamp`、`clearance_basis` 与逐单 `per_case`。快照时点之后发布的记录只会产生**新**决定，不会改写已签发的那份。
- **前排待复核不计零分**：新版推到前排但尚未复核的潮窗从评分序列中剔除并顺延，既不奖励也不惩罚；整份单据前排全待复核时记为 `无正例`/`前排待复核`，不计入平均。两套版本只在**共同复核过**的单据上取平均，避免某版靠“漏评”抬高。
- **推荐与放行依据一起生效**：`switch` 决定同时给出 `chosen_profile` 与 `clearance_basis`；`activate` 在一次性赋值中同时替换版本与放行依据，若中途失败则保留旧版。
- **中断后保留旧版**：`rollback` 回退到上一份绑定；未激活即回退返回冲突。

| 入口 | 用途 |
|---|---|
| `GET /api/v1/ranking_profiles` | 列出版本参数 |
| `POST /api/v1/ranking_switch/compare` | 两版同基回放对比 |
| `POST /api/v1/ranking_switch/decide` | 签发冻结决定（幂等入账） |
| `GET /api/v1/ranking_switch/decisions` | 已签发决定台账 |
| `POST /api/v1/ranking_switch/activate` | 原子生效推荐与放行依据 |
| `POST /api/v1/ranking_switch/rollback` | 回退旧版 |

```sh
.venv/bin/python -m shorewatch.cli switch --cutoff 5 --incumbent balanced --challenger business_forward
.venv/bin/python -m shorewatch.cli search primary --profile business_forward
```

## 内置待验场景

- **上午潮窗** · V-2、V-6、V-8
- **能见度优先** · V-8
- **浪高限制** · 核验无放行候选
