"""Relative paths within explicitly declared response roots, and standard field validation."""
import re
from .handlers import resolve_handler, metadata_capability
from .results import CatalogError, field_result, failure, FieldStatus
from .meta_fields import PlainText, external_release_date
from backend.metadata.album import validate_meta
from backend.metadata.contract import field_type
from backend.metadata.track import field_values, split_credit_names

_PATH = re.compile(r'(?:[A-Za-z_][\w-]*|\[\d+\])(?:\.[A-Za-z_][\w-]*|\[\d+\])*\Z')


def path_value(data, path):
    if path == '$': return data
    if path.startswith('$.'): path = path[2:]
    elif path.startswith('$['): path = path[1:]
    if not _PATH.fullmatch(path): raise CatalogError('mapping_invalid','无效字段路径: '+path)
    for part in re.findall(r'[A-Za-z_][\w-]*|\[\d+\]', path):
        if part.startswith('['):
            if data is None: return None
            if not isinstance(data,list): raise CatalogError('response_invalid','字段路径结构异常: '+path)
            index=int(part[1:-1]); data=data[index] if index<len(data) else None
        else:
            if data is None: return None
            if not isinstance(data,dict): raise CatalogError('response_invalid','字段路径结构异常: '+path)
            data=data.get(part)
    return data


def root(data, path, kind=dict):
    result=path_value(data,path)
    if not isinstance(result,kind): raise CatalogError('response_invalid','响应根路径异常: '+path)
    return result


def decode(cfg, raw):
    return resolve_handler(cfg.get('handlers',{}).get('decode','json.decode'))(raw)


def album_root(cfg,data): return root(data,cfg['response']['albumRoot'])
def track_roots(cfg,data):
    rows = root(data,cfg['response']['tracksRoot'],list)
    # A native handler may filter its relationship resources without changing the raw cache.
    select = metadata_capability(cfg, 'track_filter')
    return select(rows) if select else rows
def track_attrs(cfg,row): return root(row,cfg['response']['trackAttributes'])


def resolve(rule, obj, *, protected=()):
    if isinstance(rule,str): return path_value(obj,rule)
    if isinstance(rule,list):
        for candidate in rule:
            value=resolve(candidate,obj,protected=protected)
            if value: return value
        return None
    if 'handler' in rule:
        handler=resolve_handler(rule['handler'])
        context = {'protected': protected} if handler.protected_names else {}
        if 'inputs' in rule: return handler(**{k:path_value(obj,p) for k,p in rule['inputs'].items()}, **context)
        return handler(obj, **context)
    return path_value(obj,rule['path'])


def normalize(scope, field, raw, protected=()):
    kind = field_type(scope, field)
    if kind=='date':
        raw=external_release_date(raw)
    if scope=='album':
        if kind=='long_text' and isinstance(raw,str):
            p=PlainText(); p.feed(raw); p.close(); raw=''.join(p.parts).strip()
        return validate_meta({field:raw},{})[0].get(field)
    if kind=='names':
        if not isinstance(raw,(str,list)): raise ValueError('无效创作者名单')
        return split_credit_names(raw,protected)
    return field_values(field,raw if kind in ('genre','credits') else [raw])


def extract(cfg,scope,field,obj,protected=(),*,resource_obj=None):
    rule=cfg['mapping'][scope][field]
    if rule is None: return field_result(FieldStatus.UNSUPPORTED,reason='field_unsupported',message='该来源不支持此字段')
    try:
        if isinstance(rule,dict) and 'resource' in rule:
            if resource_obj is None: return field_result(FieldStatus.UNAVAILABLE,reason='resource_missing',message='缺少所需元数据资源')
            obj=resource_obj
        raw=resolve(rule,obj,protected=protected)
        if raw is None or raw==[] or isinstance(raw,str) and not raw.strip():
            return field_result(FieldStatus.MISSING,reason='field_empty',message='该商品暂无此信息')
        try: value=normalize(scope,field,raw,protected)
        except (ValueError,TypeError): return field_result(FieldStatus.UNAVAILABLE,reason='value_invalid',message='字段值无效')
        return field_result(FieldStatus.AVAILABLE,value) if value else field_result(FieldStatus.MISSING,reason='field_empty',message='该商品暂无此信息')
    except (ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:
        return failure(exc)


def album_fields(cfg,data,resources=None):
    obj=album_root(cfg,data)
    results={}
    for field,rule in cfg['mapping']['album'].items():
        resource=(resources or {}).get(rule.get('resource')) if isinstance(rule,dict) else None
        results[field]=extract(cfg,'album',field,obj,resource_obj=album_root(cfg,resource) if resource is not None else None)
    return {k:r.value for k,r in results.items() if r.status is FieldStatus.AVAILABLE},results
