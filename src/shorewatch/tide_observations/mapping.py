from itertools import groupby
from operator import itemgetter
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import math

from .contracts import Isolation, TideWindow, ShoreForecast

SCHEMA = {'coast': 'text',
 'start': 'int',
 'end': 'int',
 'height': 'int',
 'visibility': 'int',
 'phase': 'int',
 'reports': 'int',
 'sightings': 'int',
 'access': 'bool'}


def utc(value):
    if not isinstance(value,str):
        raise ValueError('记录缺少带时区时间')
    when=datetime.fromisoformat(value.replace('Z','+00:00'))
    if when.utcoffset() is None:
        raise ValueError('记录时间无时区')
    return when


def canonical(data):
    return json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def scalar_checks():
    return {'bool':lambda element:element in (True,False) and type(element) is bool,
            'text':lambda element:isinstance(element,str) and bool(element.strip()) and len(element)<=640,
            'int':lambda element:type(element) is int and 0<=element<=1_000_000_000,
            'number':lambda element:type(element) in (int,float) and 0<=element<=1_000_000_000 and math.isfinite(element)}


def compile_guard(spec):
    if isinstance(spec,str):
        return scalar_checks()[spec]
    if isinstance(spec,list):
        child=compile_guard(spec[0])
        return lambda data:isinstance(data,list) and len(data)<=48 and all(map(child,data))
    cell_checks=tuple(map(compile_guard,spec))
    def match_row(data):
        return isinstance(data,list) and len(data)==len(cell_checks) and all(check(value) for check,value in zip(cell_checks,data))
    return match_row


FACT_CHECKS={field:compile_guard(spec) for field,spec in SCHEMA.items()}


def matches(value,spec):
    return compile_guard(spec)(value)


def record(key,entry,declared,start,until):
    values=entry.get('facts')
    if not isinstance(values,dict):
        raise ValueError('业务字段缺失或类型异常')
    details={code:values.get(code) for code in FACT_CHECKS}
    if any(not test(details[code]) for code,test in FACT_CHECKS.items()):
        raise ValueError('业务字段缺失或类型异常')
    faults=verify_facts(details)
    if faults:
        raise ValueError('、'.join(faults))
    primary=(entry.get('title'),entry.get('index_text'),entry.get('group'))
    if not all(map(scalar_checks()['text'],primary)):
        raise ValueError('缺少可检索的业务描述')
    return TideWindow(key,entry['revision'],declared,start,until,entry['status'],*primary,details)





def candidates(entries,cutoff,quality):
    for payload in entries:
        ref=payload.get('id') if isinstance(payload,dict) else None
        if not matches(ref,'text'):
            quality.add(('未标识记录','标识缺失'))
            continue
        try:
            registered=utc(payload.get('published_at'))
            if cutoff<registered:
                continue
            first=utc(payload.get('effective_from'))
            until=None if payload.get('effective_to') is None else utc(payload['effective_to'])
            if until is not None and first>=until:
                raise ValueError('生效区间倒置')
            level=payload.get('revision')
            valid_revision=type(level) is int and level>0
            if not valid_revision or payload.get('status') not in {'live','retired'}:
                raise ValueError('修订或状态无效')
            if first<=cutoff and (until is None or cutoff<until):
                yield (ref,level,registered,first,until,canonical(payload),payload)
        except (OverflowError,TypeError,ValueError) as problem:
            quality.add((ref,str(problem)))


def effective_entry(revisions):
    tip=next(revisions)
    precedence=tip[1:3]
    for alternative in revisions:
        if alternative[1:3]!=precedence:
            break
        if alternative[5]!=tip[5]:
            raise ValueError('同一修订存在冲突')
    if tip[-1]['status']=='retired':
        raise ValueError('已下架')
    ref,_,registered,first,until,_,payload=tip
    return record(ref,payload,registered,first,until)


def materialize(events, cutoff):
    quality=set()
    rows=[]
    stream=sorted(candidates(events,cutoff,quality),key=itemgetter(0,1,2),reverse=True)
    for ref,items in groupby(stream,key=itemgetter(0)):
        try:
            rows.append(effective_entry(items))
        except ValueError as error:
            quality.add((ref,str(error)))
    sorted_rows=tuple(reversed(rows))
    manifest=[(tide_interval.key,tide_interval.revision,tide_interval.title,tide_interval.group,tide_interval.index_text,tide_interval.facts) for tide_interval in sorted_rows]
    return ShoreForecast(sorted_rows,tuple(Isolation(*flag) for flag in sorted(quality)),hashlib.sha256(canonical(manifest).encode()).hexdigest())


def verify_facts(tide_interval):
    checks=[(0<=tide_interval['start']<tide_interval['end']<=1440,'潮窗时段无效'),
            (tide_interval['sightings']<=tide_interval['reports'],'目击次数高于观测量'),
            (0<=tide_interval['phase']<745,'观测潮相需在半日潮周期内')]
    return [label for allowed,label in checks if not allowed]
