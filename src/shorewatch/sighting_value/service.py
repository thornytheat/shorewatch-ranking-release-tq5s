from collections import defaultdict,Counter
from dataclasses import replace
from heapq import heapify,heappop,heappush
from math import isfinite
from .contracts import ObservationWindow,RankingProfile,Selection
from .scoring import utility,postprocess

BUSINESS_MIX=0.82
REPEAT_COST=0.045

BASELINE_PROFILE=RankingProfile('balanced','平衡版',BUSINESS_MIX,REPEAT_COST)
PROFILE_LIBRARY={profile.key:profile for profile in (
    BASELINE_PROFILE,
    RankingProfile('business_forward','业务前置版',0.90,0.045),
    RankingProfile('relevance_forward','检索前置版',0.66,0.045),
)}


def resolve_profile(profile):
    if profile is None:
        return BASELINE_PROFILE
    if isinstance(profile,str):
        selected=PROFILE_LIBRARY.get(profile)
        if selected is None:
            raise ValueError('未知排序版本')
        return selected
    if isinstance(profile,RankingProfile):
        profile.validate()
        return profile
    raise ValueError('排序版本无效')


def queues(rules,context,profile=()):
    profile=resolve_profile(profile or None)
    streams=defaultdict(list)
    for weather_check in rules.admitted:
        benefit,deductions=utility(weather_check.business_row,context,weather_check.evidence)
        if not isfinite(benefit) or not 0<=benefit<=1+1e-10:
            raise ValueError('业务得分无效')
        prop=weather_check.relevance
        score=profile.business_mix*benefit+(1-profile.business_mix)*prop
        option=ObservationWindow(weather_check.key,weather_check.title,weather_check.group,weather_check.revision,score,prop,benefit,dict(weather_check.evidence,**deductions))
        streams[weather_check.group].append(option)
    return {name:iter(sorted(options,key=lambda x:(-x.score,-x.utility,x.key))) for name,options in streams.items()}


def select(request,business,profile=()):
    profile=resolve_profile(profile or None)
    by_group=queues(business,request.shift_constraints,profile)
    recent=Counter()
    def entry(option):
        discount=(1-profile.repeat_cost)**recent[option.group]
        return (-option.score*discount,-option.utility,option.key,option)
    next_in_group=[entry(next(values)) for values in by_group.values()]
    heapify(next_in_group)
    recommendations=[]
    while next_in_group:
        value,_,ref,choice=heappop(next_in_group)
        annotations={**choice.evidence,'same_source_before':recent[choice.group]}
        recommendations.append(replace(choice,score=-value,evidence=annotations))
        recent[choice.group]+=1
        next_choice=next(by_group[choice.group],None)
        if next_choice:
            heappush(next_in_group,entry(next_choice))
    cut=request.top_k
    lineup=tuple(recommendations[:cut])
    return Selection(lineup,tuple(recommendations[cut:]),postprocess(lineup,request.shift_constraints))


def text_baseline(guard,signals,limit):
    allow={entry.key for entry in guard.admitted}
    baseline=[]
    for watch_window in signals.channels.get('text',()):
        if watch_window in allow:
            baseline.append(watch_window)
        if len(baseline)>=limit:
            break
    return baseline

TRADEOFF_FIELDS = (('usable_window_minutes', 'available_observation_minutes'),
 ('wave_cm', 'wave_limit_metric'))


def shortlist_tradeoffs(selection):
    cards=[]
    offering=selection.ordered
    for idea in offering:
        entry={'candidate':idea.key,'group':idea.group}
        for key, label in TRADEOFF_FIELDS:
            entry[label]=idea.evidence[key]
        entry['rank_score']=round(idea.score,6)
        entry['business_weight']=round(idea.utility,6)
        cards.append(entry)
    if not offering:
        return {'leading':None,'score_margin':None,'review_options':[]}
    lead,*remaining=offering
    margin=max(0,lead.score-remaining[0].score) if remaining else None
    return {'leading':lead.key,'score_margin':round(margin,6) if margin is not None else None,
            'review_options':cards,'fallback_sources':sorted({lookout_option.group for lookout_option in remaining if lookout_option.group!=lead.group})}
