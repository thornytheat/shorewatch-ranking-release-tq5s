from dataclasses import dataclass
from itertools import islice

from .watch_request.service import parse,describe_request
from .tide_observations.service import snapshot,snapshot_receipt
from .tide_neighbors.service import retrieve
from .lookout_clearance.service import assess,review_matrix
from .sighting_value.service import select,shortlist_tradeoffs,text_baseline
from .watch_log.service import trace,evaluate_results
from .settings import case_records,source_records


@dataclass(frozen=True,slots=True)
class EvidenceChain:
    request: object
    view: object
    recall: object
    eligibility: object
    selection: object
    profile: object=None

    def receipt(self):
        order=self.request
        chosen=self.selection.as_receipt()
        denied=[item.as_receipt() for item in self.eligibility.rejected]
        ruling=trace(order,self.view,self.recall,self.eligibility,self.selection)
        comparison=text_baseline(self.eligibility,self.recall,order.top_k)
        scope=review_matrix(self.eligibility)
        details=shortlist_tradeoffs(self.selection)
        from .sighting_value.service import resolve_profile
        chosen_profile=resolve_profile(self.profile).key
        ruling.update(ranking_profile=chosen_profile)
        return {'audit':ruling,'baseline':comparison,'rejections':denied,'tradeoffs':details,'review_by_dimension':scope,**chosen}

    def stage(self,name):
        if name=='audit':
            return self.receipt()
        if name in ('recall','eligibility','ranking'):
            return getattr(self,{'ranking':'selection'}.get(name,name)).as_receipt()
        return {'request':lambda:describe_request(self.request),'snapshot':lambda:snapshot_receipt(self.view)}[name]()


def assemble(payload, input_feed, profile=None):
    order=parse(payload)
    yield order
    input_view=snapshot(input_feed,order.as_of)
    yield input_view
    recalled=retrieve(order,input_view)
    yield recalled
    qualified=assess(order,input_view,recalled)
    yield qualified
    yield select(order,qualified,profile)


def run_search(body,data,profile=None):
    chain=assemble(body,data,profile)
    request,view,recall,eligibility,selection=chain
    return EvidenceChain(request,view,recall,eligibility,selection,profile)


def replay(casebook,feed,cutoff=5,profile=None):
    if cutoff<1 or cutoff>30 or len(casebook)>60:
        raise ValueError('评估请求超出截位或批量限制')
    outcomes={}
    for sample in casebook:
        payload=sample['request'].copy()
        payload['top_k']=cutoff
        evaluation=run_search(payload,feed,profile)
        outcomes[sample['key']]=evaluation.receipt()
    result=evaluate_results(outcomes,casebook,cutoff)
    result.update(cutoff=cutoff,funnel_by_case={key:case['audit']['counts'] for key,case in outcomes.items()})
    return result


def sample_case(label):
    choices=[entry for entry in case_records() if entry['key']==label]
    if not choices:
        raise KeyError(label)
    return choices[0]


def sample_run(label):
    archived=sample_case(label)
    return run_search(archived['request'],source_records())
