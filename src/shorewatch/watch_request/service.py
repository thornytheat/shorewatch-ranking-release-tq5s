from dataclasses import dataclass
from .contracts import RequestError,WatchShift
from .parsing import tokenize,typed,instant,fragments,MAX_TEXT

FIELD_RULES={'coast': ('text', '海岸片区'),
 'start': ('int', '值班开始分钟'),
 'end': ('int', '值班结束分钟'),
 'min_minutes': ('int', '最短观测分钟'),
 'wave': ('int', '最大浪高厘米'),
 'min_vis': ('int', '最低能见米'),
 'phase': ('int', '目标潮相分钟')}
BUSINESS_LIMITS={'start': (0, 1439), 'end': (1, 1440), 'phase': (0, 744), 'min_minutes': (1, 600)}


@dataclass(frozen=True)
class Field:
    kind: str
    title: str
    limits: tuple | None

    def clean(self,lookout_option):
        value=typed(lookout_option,self.kind)
        if not self.limits:
            return value
        minimum,maximum=self.limits
        if value<minimum or value>maximum:
            raise ValueError(f'{self.title}不在 {minimum}–{maximum} 范围内')
        return value


FORM={code:Field(*rule,BUSINESS_LIMITS.get(code)) for code,rule in FIELD_RULES.items()}


def parse(body):
    if not isinstance(body,dict):
        raise RequestError(dict(request='查询单必须为对象'))
    invalid={}
    raw=body.get('text','')
    k=body.get('top_k',8)
    if not isinstance(raw,str) or len(raw)>MAX_TEXT:
        invalid['text']='关键词字数超限'
    if type(k) is not int or k<1 or k>30:
        invalid['top_k']='应为 1 至 30 的整数'
    try:
        timestamp=instant(body.get('as_of'))
    except ValueError as problem:
        invalid['as_of']=str(problem)
    supplied=body.get('criteria')
    if not isinstance(supplied,dict):
        raise RequestError({**invalid,'criteria':'查询表单缺失'})
    answers={}
    invalid.update({name:'未知业务条件' for name in sorted(supplied.keys()-FORM.keys())})
    for name,field in FORM.items():
        try:
            if name not in supplied:
                raise ValueError('缺少'+field.title)
            answers[name]=field.clean(supplied[name])
        except ValueError as issue:
            invalid[name]=str(issue)
    if invalid:
        raise RequestError(invalid)
    verify_business_fields(answers)
    return WatchShift(raw,timestamp,answers,tokenize(raw),k)


def describe_request(order):
    return {'text':order.text,'criteria':order.shift_constraints,'as_of':order.as_of.isoformat(),'top_k':order.top_k,
            'terms':[dict(term=lookout_option.term,offset=[lookout_option.start,lookout_option.end],excerpt=lookout_option.excerpt(order.text)) for lookout_option in order.terms]}

def verify_business_fields(business):
    invalid={}
    if business['start']>=business['end']:
        invalid['end']='值班截止须晚于开始'
    if invalid:
        raise RequestError(invalid)
