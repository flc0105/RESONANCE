"""Load user-owned provider manifests; shipped presets are installed once."""
import json
import hashlib
import re
from enum import Enum
from pathlib import Path
from .handlers import resolve_handler, missing_modules
from ...album_meta import FIELDS as ALBUM_FIELDS
from ...track_meta import FIELDS as TRACK_FIELDS

PRESETS = Path(__file__).with_name('presets')
ID = re.compile(r'[a-z][a-z0-9_-]{0,63}\Z')


class ProviderRole(str, Enum):
    """Eligibility for the regular catalog workflow, independent of field mapping."""
    CORE = 'core'
    SUPPLEMENTAL = 'supplemental'


def validate(cfg, *, used_handlers=None):
    def check_handler(name):
        resolve_handler(name)
        if used_handlers is not None:
            used_handlers.add(name)

    if not isinstance(cfg, dict) or not ID.fullmatch(str(cfg.get('id',''))) or cfg['id'] in ('tag','custom'):
        raise ValueError('无效 Provider ID')
    if not isinstance(cfg.get('label'), str) or not cfg['label'].strip():
        raise ValueError('无效 Provider 名称')
    if not isinstance(cfg.get('enabled', True), bool) or not isinstance(cfg.get('order', 100), int):
        raise ValueError('无效 Provider 状态')
    if 'manualOnly' in cfg:
        raise ValueError('无效 Provider 角色声明')
    try:
        cfg['role'] = ProviderRole(cfg.get('role', ProviderRole.CORE))
    except (ValueError, TypeError):
        raise ValueError('无效 Provider 角色') from None
    handlers = cfg.get('handlers', {})
    for name in ('search','metadata','decode'):
        if name in handlers:
            check_handler(handlers[name])
        elif name != 'decode' and name not in cfg.get('api', {}):
            raise ValueError('缺少 '+name+' 请求配置')
    for name in handlers.get('resources', {}).values():
        check_handler(name)
    identity = cfg.get('identity', {})
    if not isinstance(identity,dict) or not isinstance(identity.get('storageKey','id'),str):
        raise ValueError('无效商品身份规则')
    cfg.setdefault('identity',identity)
    for name in ('handler','cacheHandler'):
        if name in identity: check_handler(identity[name])
    if 'handler' not in identity:
        re.compile(identity.get('pattern', r'[A-Za-z0-9_-]+'))
        if 'urlPattern' in identity and re.compile(identity['urlPattern']).groups!=1:
            raise ValueError('商品链接规则需要一个 ID 捕获组')
    if identity.get('managedCache') and 'metadata' not in handlers:
        raise ValueError('独立缓存需要 metadata Handler')
    from .mapping import path_value
    def check_path(path):
        if not isinstance(path,str): raise ValueError('无效路径')
        path_value(None,path)
    for key in ('albumRoot','tracksRoot','trackAttributes'):
        if not isinstance(cfg.get('response', {}).get(key), str):
            raise ValueError('缺少响应根路径 '+key)
        check_path(cfg['response'][key])
    mapping = cfg.get('mapping', {})
    if set(mapping) != {'album','track'}:
        raise ValueError('无效字段映射')
    for scope, fields in [('album',ALBUM_FIELDS),('track',TRACK_FIELDS)]:
        # 原规则：必须显式声明全部标准字段，不支持的字段也要写 null。
        # if not isinstance(mapping[scope],dict) or set(mapping[scope]) != fields:
        #     raise ValueError('必须声明全部标准字段: '+scope)
        # 允许稀疏声明；未知字段仍拒绝，未声明字段在运行时补齐为 None。
        if not isinstance(mapping[scope],dict) or not set(mapping[scope]).issubset(fields):
            raise ValueError('无效字段映射: '+scope)
        for field in fields:
            mapping[scope].setdefault(field, None)
        for rule in mapping[scope].values():
            if rule is None: continue
            if isinstance(rule,str): check_path(rule); continue
            if not isinstance(rule,dict) or not ('path' in rule or 'handler' in rule):
                raise ValueError('无效字段映射规则')
            if 'handler' in rule:
                check_handler(rule['handler'])
                for path in rule.get('inputs',{}).values(): check_path(path)
            if 'path' in rule: check_path(rule['path'])
            if 'resource' in rule and rule['resource'] not in handlers.get('resources',{}):
                raise ValueError('未注册资源 '+rule['resource'])
    match = cfg.get('matching', {})
    if not isinstance(match.get('remoteTrack'), dict):
        raise ValueError('缺少曲目身份映射')
    for key in ('localIdentityHandler',):
        if key in match: check_handler(match[key])
    for rule in match['remoteTrack'].values():
        if isinstance(rule,dict) and 'handler' in rule: check_handler(rule['handler'])
    if 'positionHandler' in match['remoteTrack']: check_handler(match['remoteTrack']['positionHandler'])
    if 'api' in cfg:
        api=cfg['api']
        from urllib.parse import urlsplit
        u=urlsplit(api['baseUrl'])
        if not u.hostname or u.scheme not in ('http','https') or u.username is not None or u.password is not None or (u.scheme=='http' and not api.get('allowHttp')):
            raise ValueError('无效 API 地址')
        for op in ('search','metadata'):
            if op not in handlers:
                spec=api[op]
                if not isinstance(spec.get('path'),str) or not isinstance(spec.get('fields'),dict) or spec.get('method','GET').upper() not in ('GET','POST'):
                    raise ValueError('无效 API 操作 '+op)
        if 'metadata' not in handlers and 'catalog' not in api['metadata']['fields']: raise ValueError('需要商品身份映射')
    return cfg


def read_config(path, *, used_handlers=None):
    return validate(json.loads(path.read_text(encoding='utf-8')), used_handlers=used_handlers)


class ProviderRegistry:
    def __init__(self, data_dir=None):
        self.path = Path(data_dir)/'extensions/catalog/providers' if data_dir is not None else PRESETS
        self._install_errors = {}
        if data_dir is not None:
            self.path.mkdir(parents=True,exist_ok=True)
            for preset in PRESETS.glob('*.json'):
                target = self.path/preset.name
                if target.exists():
                    continue
                try:
                    content = preset.read_text(encoding='utf-8')
                    with target.open('x',encoding='utf-8') as f: f.write(content)
                except FileExistsError:
                    pass
                except (OSError, UnicodeError) as exc:
                    self._install_errors[preset.name] = str(exc)
        self.reload()

    def reload(self):
        configs, unavailable, errors, owners, duplicates = {}, {}, {}, {}, set()
        errors.update({name: reason for name, reason in self._install_errors.items() if not (self.path/name).exists()})
        for path in sorted(self.path.glob('*.json')):
            try:
                used = set()
                cfg = read_config(path, used_handlers=used)
                provider = cfg['id']
                if provider in owners:
                    duplicates.add(provider)
                    errors[owners[provider]] = '重复 Provider ID'
                    raise ValueError('重复 Provider ID')
                owners[provider] = path.name
                missing = missing_modules(used)
                if missing:
                    unavailable[provider] = 'Provider 实现缺失：'+', '.join(missing)
                configs[provider] = cfg
            except (ValueError,TypeError,KeyError,OSError,AttributeError,re.error) as exc:
                errors[path.name] = str(exc)
        for provider in duplicates:
            configs.pop(provider, None)
            unavailable.pop(provider, None)
        # Publish one complete snapshot, never reuse a stale invalid configuration.
        self._state = (dict(sorted(configs.items(), key=lambda item: (item[1].get('order',100),item[0]))), unavailable, errors)

    @property
    def configs(self):
        return self._state[0]

    @property
    def unavailable(self):
        return self._state[1]

    @property
    def errors(self):
        return self._state[2]

    def signature(self):
        return hashlib.sha256(json.dumps(self._state,sort_keys=True,separators=(',',':')).encode()).hexdigest()

    def get(self, provider):
        if provider not in self.configs: raise ValueError('无效元数据来源')
        return self.configs[provider]

    def role(self, provider) -> ProviderRole | None:
        return self.configs.get(provider, {}).get('role')

    def is_supplemental(self, provider) -> bool:
        return self.role(provider) is ProviderRole.SUPPLEMENTAL

    def ids(self, *, role: ProviderRole | None = ProviderRole.CORE):
        return [p for p,cfg in self.configs.items() if cfg.get('enabled',True) and p not in self.unavailable
                and (role is None or self.role(p) is role)]

    def field_ids(self, scope, field):
        # Core tabs retain their usual behavior; supplemental sources expose supported fields.
        return [p for p in self.ids(role=None)
                if not self.is_supplemental(p) or self.supports(p,scope,field)]

    def describe(self, scope=None, field=None, *, role: ProviderRole | None = ProviderRole.CORE):
        return [dict(id=p,label=c['label'],enabled=c.get('enabled',True),
                     available=p not in self.unavailable, **({'error': self.unavailable[p]} if p in self.unavailable else {}),
                     supported=sum(v is not None for m in c['mapping'].values() for v in m.values()),
                     supportsField=c['mapping'][scope][field] is not None if scope else True,
                     role=self.role(p).value,
                     **{k:v for k,v in c.get('presentation',{}).items() if k in ('inputLabel','placeholder','sourceLabel','nativeSources','nativeLink','audioDetails','dateLabel','defaultForUnspecified','alwaysRefresh')})
                for p,c in self.configs.items() if role is None or self.role(p) is role or
                (scope and role is ProviderRole.CORE and self.supports(p,scope,field))]

    def supports(self, provider, scope, field):
        return self.get(provider)['mapping'][scope][field] is not None


def preset_registry():
    return ProviderRegistry()


from threading import RLock
from weakref import WeakValueDictionary
_REGISTRIES=WeakValueDictionary()
_LOCK=RLock()


def registry_for(data_dir=None):
    if data_dir is None: return preset_registry()
    key=str(Path(data_dir).resolve())
    with _LOCK:
        registry=_REGISTRIES.get(key)
        if registry is None:
            registry=ProviderRegistry(key);_REGISTRIES[key]=registry
        return registry
