from typing import Annotated,Literal
from functools import partial

from fastapi import APIRouter,Body,FastAPI,HTTPException,Query
from fastapi.responses import JSONResponse

from .flow import run_search,replay
from .settings import TITLE, ROLE, FORM, SCENARIO, case_records, source_records, WORKBENCH
from .watch_request.contracts import RequestError
from .watch_request.service import FIELD_RULES,describe_request,parse
from .ranking_switch.service import decide,activate,rollback,compare,fresh_workbench
from .ranking_switch.ledger import LEDGER

app=FastAPI(title=TITLE,description=SCENARIO,redoc_url=None)
search_router=APIRouter(prefix='/api/v1',tags=[FORM])
review_router=APIRouter(prefix='/api/v1',tags=['复核与离线评估'])
Stage=Literal['request','snapshot','recall','eligibility','ranking','audit']
_WORKBENCH=fresh_workbench()


@app.exception_handler(RequestError)
def invalid_form(request,error):
    return JSONResponse({'code':'REQUEST_INVALID','fields':error.errors},status_code=422)


@app.get('/healthz',tags=['服务状态'])
def health_check():
    return dict(status='ok',service=TITLE,records_loaded=len(source_records()))


@search_router.get('/schema')
def schema():
    forms=[dict(name=key,type=trait,label=title) for key,(trait,title) in FIELD_RULES.items()]
    return dict(form=FORM,title=TITLE,fields=forms)


@review_router.get('/cases')
def stored_forms():
    return [{key:value for key,value in sample.items() if key!='judgments'} for sample in case_records()]


def run_stage(phase,external:Annotated[dict,Body(description=FORM)]):
    if phase=='request':
        return describe_request(parse(external))
    return run_search(external,source_records(),_WORKBENCH.binding.profile).stage(phase)


for slug,step in (('watch_request', 'request'), ('tide_observations', 'snapshot'), ('tide_neighbors', 'recall'), ('lookout_clearance', 'eligibility'), ('sighting_value', 'ranking'), ('watch_log', 'audit'), ('search', 'audit')):
    action=partial(run_stage,step)
    search_router.add_api_route('/'+slug,action,methods=['POST'],name=slug,operation_id=slug)


@review_router.get('/cases/{key}/result')
def stored_result(key:str,stage:Stage='audit'):
    selected=next((sample for sample in case_records() if sample['key']==key),None)
    if selected is None:
        raise HTTPException(404,'单据编号不存在')
    return run_stage(stage,selected['request'])


@review_router.get('/evaluate')
def benchmark(cutoff:Annotated[int,Query(ge=1,le=30)]=5):
    feed=source_records()
    return replay(case_records(),feed,cutoff)


@review_router.get('/ranking_profiles')
def ranking_profiles():
    from .sighting_value.service import PROFILE_LIBRARY
    return [dict(key=profile.key,label=profile.label,business_mix=profile.business_mix,
                 repeat_cost=profile.repeat_cost) for profile in PROFILE_LIBRARY.values()]


@review_router.post('/ranking_switch/compare')
def ranking_switch_compare(payload:Annotated[dict,Body()]):
    incumbent=payload.get('incumbent','balanced'); challenger=payload.get('challenger','business_forward')
    cutoff=payload.get('cutoff',5)
    if type(cutoff) is not int or not 1<=cutoff<=30:
        raise HTTPException(422,'截位应为 1 至 30 的整数')
    try:
        frozen,scores,basis=compare(case_records(),source_records(),cutoff,incumbent,challenger)
    except ValueError as issue:
        raise HTTPException(422,str(issue))
    return {'clearance_basis':basis,'frozen_stamps':[case.snapshot_stamp for case in frozen],
            'scores':[score.as_receipt() for score in scores]}


@review_router.post('/ranking_switch/decide')
def ranking_switch_decide(payload:Annotated[dict,Body()]):
    incumbent=payload.get('incumbent','balanced'); challenger=payload.get('challenger','business_forward')
    cutoff=payload.get('cutoff',5)
    if type(cutoff) is not int or not 1<=cutoff<=30:
        raise HTTPException(422,'截位应为 1 至 30 的整数')
    try:
        decision=decide(case_records(),source_records(),cutoff,incumbent,challenger)
        receipt=LEDGER.issue(decision)
    except ValueError as issue:
        raise HTTPException(422,str(issue))
    return receipt


@review_router.get('/ranking_switch/decisions')
def ranking_switch_decisions():
    return LEDGER.entries()


@review_router.post('/ranking_switch/activate')
def ranking_switch_activate(payload:Annotated[dict,Body()]):
    global _WORKBENCH
    incumbent=payload.get('incumbent','balanced'); challenger=payload.get('challenger','business_forward')
    cutoff=payload.get('cutoff',5)
    if type(cutoff) is not int or not 1<=cutoff<=30:
        raise HTTPException(422,'截位应为 1 至 30 的整数')
    try:
        decision=decide(case_records(),source_records(),cutoff,incumbent,challenger)
        LEDGER.issue(decision)
        _WORKBENCH=activate(_WORKBENCH,decision)
    except ValueError as issue:
        raise HTTPException(422,str(issue))
    return {'binding':_WORKBENCH.binding.as_receipt(),'decision':decision.as_receipt()}


@review_router.post('/ranking_switch/rollback')
def ranking_switch_rollback():
    global _WORKBENCH
    try:
        _WORKBENCH=rollback(_WORKBENCH)
    except ValueError as issue:
        raise HTTPException(409,str(issue))
    return _WORKBENCH.binding.as_receipt()


@app.get('/api/v1/workbench_binding',include_in_schema=False)
def workbench_binding():
    return _WORKBENCH.binding.as_receipt()


app.include_router(search_router)
app.include_router(review_router)
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

app.mount('/assets',StaticFiles(directory=WORKBENCH/'assets'),name='assets')

@app.get('/',include_in_schema=False)
def workbench():
    return FileResponse(WORKBENCH/'index.html')
