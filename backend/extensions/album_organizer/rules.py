"""Organizer folder safety and year selection for an already identified source."""
import re
from backend.library.sources import first, source_id


def source_label(value):
    if not isinstance(value, str):
        raise ValueError('无效来源')
    value = value.strip()
    if not value or len(value) > 80 or re.search(r'[\x00-\x1f\x7f/\\:*?"<>|\[\]]', value):
        raise ValueError('来源不能为空或包含非法目录字符')
    return value


def year_of(value):
    match=re.match(r'^([0-9]{4})(?=$|[-/. T]|[0-9]{4}$)',str(value or '').strip())
    return match[1] if match and match[1]!='0000' else ''


def year_for(fields,source):
    source=source_id(source)
    if source=='mora': return ''
    keys=('year',) if source=='ototoy' else ('albumreleasedate','date') if source in ('qobuz','amazon_music') else ('albumreleasedate','year','date')
    return next((y for key in keys if (y:=year_of(first(fields,key)))), '')
