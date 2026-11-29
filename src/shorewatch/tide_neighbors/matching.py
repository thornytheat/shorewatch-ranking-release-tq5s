from ..watch_request.service import tokenize
from collections import Counter
from math import exp
from math import log1p,sqrt


def shingles(raw):
    boundary=' '.join(value.term for value in tokenize(raw) if value.end-value.start==1 or len(value.term)>2)
    compact=boundary.replace(' ','')
    return Counter(compact[j:j+3] for j in range(len(compact)-2))


def lexical(request, records):
    query_tokens=request.distinct_terms
    query_shingles=shingles(request.text)
    if not query_tokens:
        return {}
    results={}
    for record in records:
        watch_window=shingles(record.index_text)
        terms={token.term for token in tokenize(record.title+' '+record.index_text)}
        common=query_tokens&terms
        overlap=sum((query_shingles&watch_window).values())
        size=sqrt(sum(query_shingles.values())*sum(watch_window.values()))
        similarity=overlap/size if size else 0
        result=.70*len(common)/len(query_tokens)+.30*similarity
        if result:
            results[record.key]=result
    return results


def phase_distance(a,b,cycle=745):
    delta=(a-b)%cycle
    return min(delta,cycle-delta)


def signal(tide_interval,request,world):
    enter=max(request['start'],tide_interval['start']); leave=min(request['end'],tide_interval['end'])
    duration=max(0,leave-enter)
    gap=phase_distance(tide_interval['phase'],request['phase'])
    same=tide_interval['coast']==request['coast']
    return same*(exp(-gap/155)+min(1,duration/90)),{'phase_gap':gap,'coast_match':same,'window_start':enter,'window_end':leave,
            'overlap_minutes':duration,'wave_cm':tide_interval['height'],'visibility_m':tide_interval['visibility']}
