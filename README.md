> 本地环境准备见 [RUNNING.md](RUNNING.md)。当前执行环境不提供 Docker，不要先尝试 `docker compose`。

# 海岸观鲸志愿观测时段推荐

岸上观测队长通过巡测排班单核对候选。潮相流动尺度、能见风浪、站点观测时段排序。

## 开始验证

```sh
docker compose up -d --build
docker compose exec -T app pytest -q
docker compose exec -T app python -m shorewatch.cli search primary
```

本地端口为 `18212`。查询接口为 `POST /api/v1/search`，接口清单位于 `/docs`。工作台从 `/` 打开。

```sh
docker compose exec -T app python -m shorewatch.cli cases
docker compose exec -T app python -m shorewatch.cli search exception
docker compose exec -T app python -m shorewatch.cli evaluate --cutoff 5
docker compose exec -T app python -m shorewatch.cli switch --cutoff 5 --incumbent balanced --challenger business_forward
```

## 输入和复核

- 使用 `GET /api/v1/cases` 获取完整查询样例。将 `request` 对象发送到搜索接口，可修改业务条件进行复盘。
- 若需使用新台账，将文件挂载到容器并执行 `python -m shorewatch.cli inspect 请求.json --ledger 台账.json`。
- `results` 是放行且位于截位内的候选。`alternatives` 保留同一排序中的截位外项。`rejections` 带裁决理由和证据。
- 交班前用 `POST /api/v1/ranking_switch/decide` 在两套排序版本间定下当班排序，`activate` 同时生效推荐与放行依据，`rollback` 回退旧版。详见 [字段及计算](docs/SPEC.md#当班排序的离线换版)。
- [字段及计算](docs/SPEC.md) · [模块与边界测试](docs/DEPTH.md)

| 业务模块 | 查询入口 |
|---|---|
| `watch_request` | `/api/v1/watch_request` |
| `tide_observations` | `/api/v1/tide_observations` |
| `tide_neighbors` | `/api/v1/tide_neighbors` |
| `lookout_clearance` | `/api/v1/lookout_clearance` |
| `sighting_value` | `/api/v1/sighting_value` |
| `watch_log` | `/api/v1/watch_log` |
| `ranking_switch` | `/api/v1/ranking_switch/compare` |
