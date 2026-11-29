import json

from shorewatch.cli import main


def test_cli_json_success(capsys):
    assert main(['search','primary'])==0
    result=json.loads(capsys.readouterr().out)
    assert result['results']
    assert 'V-2' in result['audit']['selection_order']


def test_cli_unknown_case_is_an_error(capsys):
    assert main(['search','absent'])==2
    captured=capsys.readouterr()
    assert json.loads(captured.err)['code']=='OPERATION_FAILED'
    assert captured.out==''


def test_cli_evaluate(capsys):
    assert main(['evaluate','--cutoff','3'])==0
    result=json.loads(capsys.readouterr().out)
    assert result['cutoff']==3
    assert result['judged']==2


def test_cli_custom_request_does_not_mutate_samples(capsys,tmp_path):
    import shorewatch.settings as settings
    payload=settings.case_records()[0]['request']; payload['top_k']=1
    path=tmp_path/'request.json'
    path.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
    assert main(['inspect',str(path)])==0
    result=json.loads(capsys.readouterr().out)
    assert len(result['results'])==1
    assert settings.case_records()[0]['request']['top_k']>1


def test_cli_switch_reports_frozen_decision(capsys):
    assert main(['switch','--cutoff','5','--incumbent','balanced','--challenger','business_forward'])==0
    result=json.loads(capsys.readouterr().out)
    assert result['frozen_stamp']
    assert result['clearance_basis']
    assert result['chosen_profile'] in {'balanced','business_forward'}
    assert len(result['scores'])==2


def test_cli_search_with_profile_stamps_receipt(capsys):
    assert main(['search','primary','--profile','business_forward'])==0
    result=json.loads(capsys.readouterr().out)
    assert result['audit']['ranking_profile']=='business_forward'
