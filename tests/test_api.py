from fastapi.testclient import TestClient

from shorewatch.api import app
from shorewatch.settings import case_records

client=TestClient(app)


def test_openapi_document_exposes_business_domains():
    routes=client.get('/openapi.json').json()['paths']
    assert {'/api/v1/watch_request', '/api/v1/tide_observations', '/api/v1/tide_neighbors', '/api/v1/lookout_clearance', '/api/v1/sighting_value', '/api/v1/watch_log'}<=routes.keys()
    assert client.get('/docs').status_code==200


def test_case_and_post_serve_same_receipt():
    sample=client.get('/api/v1/cases/primary/result')
    actual=client.post('/api/v1/search',json=case_records()[0]['request'])
    assert sample.status_code==actual.status_code==200
    assert sample.json()==actual.json()
    assert sample.json()['results']


def test_typed_error_is_http_422():
    payload=case_records()[0]['request'].copy(); payload['criteria']={}
    response=client.post('/api/v1/search',json=payload)
    assert response.status_code==422
    assert response.json()['code']=='REQUEST_INVALID'
    assert set(response.json()['fields'])=={'coast', 'end', 'min_minutes', 'min_vis', 'phase', 'start', 'wave'}


def test_unknown_case_returns_404():
    response=client.get('/api/v1/cases/unknown/result')
    assert response.status_code==404


def test_evaluate_keeps_empty_truth_count():
    response=client.get('/api/v1/evaluate?cutoff=2')
    assert response.status_code==200
    assert response.json()['cases']==3
    assert response.json()['empty_truth']==1


def test_ranking_profiles_are_listed():
    response=client.get('/api/v1/ranking_profiles')
    assert response.status_code==200
    keys={profile['key'] for profile in response.json()}
    assert {'balanced','business_forward','relevance_forward'}<=keys


def test_ranking_switch_compare_uses_shared_basis():
    response=client.post('/api/v1/ranking_switch/compare',
                         json={'incumbent':'balanced','challenger':'business_forward','cutoff':5})
    assert response.status_code==200
    body=response.json()
    assert len(body['scores'])==2
    assert {score['profile'] for score in body['scores']}=={'balanced','business_forward'}
    assert body['clearance_basis']


def test_ranking_switch_decide_is_idempotent_in_ledger():
    payload={'incumbent':'balanced','challenger':'business_forward','cutoff':5}
    first=client.post('/api/v1/ranking_switch/decide',json=payload)
    second=client.post('/api/v1/ranking_switch/decide',json=payload)
    assert first.status_code==second.status_code==200
    assert first.json()==second.json()
    listed=client.get('/api/v1/ranking_switch/decisions').json()
    assert any(entry['decision_id']==first.json()['decision_id'] for entry in listed)


def test_ranking_switch_rejects_bad_cutoff():
    response=client.post('/api/v1/ranking_switch/compare',
                         json={'incumbent':'balanced','challenger':'business_forward','cutoff':99})
    assert response.status_code==422


def test_activation_binds_decided_profile_and_rollback_restores():
    import shorewatch.api as api
    api._WORKBENCH=api.fresh_workbench()
    before=client.get('/api/v1/workbench_binding').json()
    activated=client.post('/api/v1/ranking_switch/activate',
                          json={'incumbent':'balanced','challenger':'business_forward','cutoff':5})
    assert activated.status_code==200
    binding=activated.json()['binding']
    assert binding['profile']==activated.json()['decision']['chosen_profile']
    assert binding['clearance_basis']==activated.json()['decision']['clearance_basis']
    assert binding['generation']==before['generation']+1
    restored=client.post('/api/v1/ranking_switch/rollback')
    assert restored.status_code==200
    assert restored.json()['profile']==before['profile']
    assert restored.json()['generation']==before['generation']


def test_rollback_without_activation_is_conflict():
    import shorewatch.api as api
    api._WORKBENCH=api.fresh_workbench()
    assert client.post('/api/v1/ranking_switch/rollback').status_code==409
