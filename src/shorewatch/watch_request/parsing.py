from datetime import datetime, timezone
import re
import unicodedata

from .contracts import Span

TOKENS = re.compile(r'[\u3400-\u9fff]|(?:(?![\u3400-\u9fff])[^\W\d_])+|\d+', flags=re.UNICODE)
CJK = re.compile(r'[\u3400-\u9fff]')
MAX_TEXT = 640


def graphemes(raw):
    cluster=[]; position=0
    for i,letter in enumerate(raw):
        extension=unicodedata.category(letter).startswith('M')
        if not extension and cluster:
            yield position,i,''.join(cluster)
            position=i
            cluster.clear()
        cluster.append(letter)
    if cluster:
        yield position,len(raw),''.join(cluster)


def fragments(raw):
    lengths=[]
    word_forms=[]
    for left,right,unit in graphemes(raw):
        standard=unicodedata.normalize('NFKC',unit).casefold()
        for _ in range(len(standard)):
            lengths.append((left,right))
        word_forms.append(standard)
    return ''.join(word_forms),lengths


def tokenize(text):
    normalized,positions=fragments(text)
    spans=[]
    for token in TOKENS.finditer(normalized):
        start,end=token.span()
        term=token.group()
        spans.append(Span(term,positions[start][0],positions[end-1][1]))
    joined=[]
    for left,right in zip(spans,spans[1:]):
        if left.end==right.start and CJK.fullmatch(left.term) and CJK.fullmatch(right.term):
            joined.append(Span(left.term+right.term,left.start,right.end))
    return tuple(sorted((*spans,*joined),key=lambda span:(span.start,span.end,span.term)))


def instant(value):
    if not isinstance(value,str) or 'T' not in value:
        raise ValueError('需要带时区的 ISO 8601 时间')
    parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
    if parsed.utcoffset() is None:
        raise ValueError('时间必须含时区')
    return parsed.astimezone(timezone.utc)


def typed(value, kind):
    if kind=='text' and isinstance(value,str) and value.strip() and len(value)<=MAX_TEXT:
        return unicodedata.normalize('NFKC',value).strip()
    if kind=='int' and type(value) is int and 0<=value<=1_000_000_000:
        return value
    if kind=='bool' and type(value) is bool:
        return value
    if kind=='tags' and isinstance(value,list) and len(value)<=30:
        if all(isinstance(tag,str) and 0<len(tag.strip())<=80 for tag in value):
            return tuple(dict.fromkeys(unicodedata.normalize('NFKC',tag).strip() for tag in value))
    raise ValueError({'text':'应为非空文本','int':'应为非负整数','bool':'应为布尔值','tags':'应为短文本列表'}[kind])
