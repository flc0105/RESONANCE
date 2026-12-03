"""Organizer source labels and user-defined tag rules (not global index policy)."""
import re
from urllib.parse import urlsplit
from ...sources import first

def default_rules():
    # Defaults are editable rows, not an additional detection path.
    return [
        dict(tag='45b1d925-1448-5784-b4da-b89901050a13', op='equals', value='10006001', source='mora'),
        dict(tag='comment', op='starts_with', value='Brought to you by OTOTOY.JP', source='OTOTOY'),
        dict(tag='description', op='starts_with', value='Interprètes', source='Qobuz'),
        dict(tag='comment', op='url_host', value='music.amazon.co.jp', source='Amazon Music'),
        dict(tag='comment', op='url_host', value='play.qobuz.com', source='Qobuz'),
    ]


def source_label(value):
    if not isinstance(value, str):
        raise ValueError('无效来源')
    value = value.strip()
    if not value or len(value) > 80 or re.search(r'[\x00-\x1f\x7f/\\:*?"<>|\[\]]', value):
        raise ValueError('来源不能为空或包含非法目录字符')
    return value


def validate_rules(rows):
    if not isinstance(rows,list) or len(rows)>100:
        raise ValueError('无效来源规则')
    result=[]
    for row in rows:
        if not isinstance(row,dict): raise ValueError('无效来源规则')
        tag, op, value = (row.get(k) for k in ('tag','op','value'))
        if not isinstance(tag,str) or not tag.strip() or len(tag)>128 or not isinstance(value,str) or not value or len(value)>1024 or op not in ('equals','starts_with','contains','url_host'):
            raise ValueError('请完整填写标签、匹配方式和匹配值')
        if op == 'url_host' and not re.fullmatch(r'[a-zA-Z0-9]+(?:[.-][a-zA-Z0-9]+)+', value):
            raise ValueError('请输入完整 URL 主机名')
        result.append(dict(tag=tag.strip().casefold(),op=op,value=value,source=source_label(row.get('source'))))
    return result


def url_host_matches(value, expected):
    for url in re.findall(r'https?://[^\s<>"\']+', value, re.IGNORECASE):
        try:
            u = urlsplit(url)
            if u.username is None and u.password is None and u.port in (None, 80, 443) and u.hostname == expected.casefold():
                return True
        except ValueError:
            continue
    return False


def source_for(fields, rules):
    for rule in rules:
        expected = rule['value']
        for value in fields.get(rule['tag'], []):
            if {'equals': lambda: value == expected,
                'starts_with': lambda: value.startswith(expected),
                'contains': lambda: expected in value,
                'url_host': lambda: url_host_matches(value, expected)}[rule['op']]():
                return rule['source']
    return ''


def year_of(value):
    match=re.match(r'^([0-9]{4})(?=$|[-/. T]|[0-9]{4}$)',str(value or '').strip())
    return match[1] if match and match[1]!='0000' else ''


def year_for(fields,source):
    if source=='mora': return ''
    keys=('year',) if source=='OTOTOY' else ('albumreleasedate','date') if source in ('Qobuz','Amazon Music') else ('albumreleasedate','year','date')
    return next((y for key in keys if (y:=year_of(first(fields,key)))), '')
