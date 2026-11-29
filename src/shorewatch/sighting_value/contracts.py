from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class RankingProfile:
    key: str
    label: str
    business_mix: float
    repeat_cost: float

    def validate(self):
        if not (isinstance(self.key,str) and self.key and isinstance(self.label,str) and self.label):
            raise ValueError('排序版本缺少标识')
        if not (0<=self.business_mix<=1):
            raise ValueError('业务权重越界')
        if not (0<=self.repeat_cost<1):
            raise ValueError('同源折扣越界')


@dataclass(frozen=True, slots=True)
class ObservationWindow:
    key: str
    title: str
    group: str
    revision: int
    score: float
    original_score: float
    utility: float
    evidence: dict[str,Any]

    def as_receipt(self, order):
        return {'id':self.key,'title':self.title,'group':self.group,'revision':self.revision,'rank':order,
                'score':round(self.score,6),'relevance':round(self.original_score,6),'business_score':round(self.utility,6),
                'evidence':self.evidence}


@dataclass(frozen=True, slots=True)
class Selection:
    ordered: tuple[ObservationWindow,...]
    alternatives: tuple[ObservationWindow,...]
    additional: dict[str,Any]

    def as_receipt(self):
        return {'results':[row.as_receipt(i) for i,row in enumerate(self.ordered,1)],
                'alternatives':[row.as_receipt(i) for i,row in enumerate(self.alternatives,len(self.ordered)+1)],
                'decision':self.additional}
