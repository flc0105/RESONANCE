"""Load user-owned provider manifests; shipped presets are installed once."""
import json
import hashlib
import re
from pathlib import Path
from threading import RLock
from weakref import WeakValueDictionary
from .handlers import resolve_handler, metadata_capability
from backend.metadata.contract import keys

PROVIDERS = Path(__file__).with_name('providers')
ID = re.compile(r'[a-z][a-z0-9_-]{0,63}\Z')


def validate(cfg):
    check_handler = resolve_handler

    if not isinstance(cfg, dict) or not ID.fullmatch(str(cfg.get('id',''))) or cfg['id'] in ('tag','custom'):
        raise ValueError('无效 Provider ID')
    if not isinstance(cfg.get('label'), str) or not cfg['label'].strip():
        raise ValueError('无效 Provider 名称')
    source = cfg.get('source', cfg['id'])
    if not isinstance(source, str) or not ID.fullmatch(source) or source in ('tag', 'custom'):
        raise ValueError('无效元数据来源 ID')
    if not isinstance(cfg.get('enabled', True), bool) or not isinstance(cfg.get('order', 100), int):
        raise ValueError('无效 Provider 状态')
    handlers = cfg.get('handlers', {})
    for name in ('search','metadata','decode'):
        if name in handlers:
            check_handler(handlers[name])
        elif name != 'decode' and name not in cfg.get('api', {}):
            raise ValueError('缺少 '+name+' 请求配置')
    identity = cfg.get('identity', {})
    if not isinstance(identity,dict):
        raise ValueError('无效商品身份规则')
    if not isinstance(identity.get('storageKey','id'),str):
        raise ValueError('无效商品身份规则')
    if 'handler' in identity: check_handler(identity['handler'])
    if 'handler' not in identity:
        re.compile(identity.get('pattern', r'[A-Za-z0-9_-]+'))
        if 'urlPattern' in identity and re.compile(identity['urlPattern']).groups!=1:
            raise ValueError('商品链接规则需要一个 ID 捕获组')
    if 'cacheHandler' in identity: check_handler(identity['cacheHandler'])
    cfg.setdefault('identity',identity)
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
    resources = {}
    for scope in ('album', 'track'):
        configured = mapping[scope]
        if not isinstance(configured, dict):
            raise ValueError('无效字段映射: '+scope)
        mapping[scope] = {key: configured.get(key) for key in keys(scope)}
        for rule in mapping[scope].values():
            if rule is None: continue
            if isinstance(rule,str): check_path(rule); continue
            if not isinstance(rule,dict) or not ('path' in rule or 'handler' in rule):
                raise ValueError('无效字段映射规则')
            if 'handler' in rule:
                check_handler(rule['handler'])
                for path in rule.get('inputs',{}).values(): check_path(path)
            if 'path' in rule: check_path(rule['path'])
            if 'resource' in rule:
                resource = rule['resource']
                if resource not in handlers.get('resources', {}):
                    raise ValueError('未注册资源 '+resource)
                resources[resource] = handlers['resources'][resource]
                check_handler(resources[resource])
    if 'resources' in handlers:
        handlers['resources'] = resources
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


def read_config(path):
    return validate(json.loads(path.read_text(encoding='utf-8')))


class ProviderRegistry:
    def __init__(self, provider_dir=None):
        self.path = Path(provider_dir) if provider_dir is not None else PROVIDERS
        self.path.mkdir(parents=True,exist_ok=True)
        self.reload()

    def reload(self):
        configs, errors, owners, duplicates = {}, {}, {}, set()
        for path in sorted(self.path.glob('*.json')):
            try:
                cfg = read_config(path)
                provider = cfg['id']
                if provider in owners:
                    duplicates.add(provider)
                    errors[owners[provider]] = '重复 Provider ID'
                    raise ValueError('重复 Provider ID')
                owners[provider] = path.name
                configs[provider] = cfg
            except (ValueError,TypeError,KeyError,OSError,AttributeError,re.error) as exc:
                errors[path.name] = str(exc)
        for provider in duplicates:
            configs.pop(provider, None)

        # Publish one complete snapshot, never reuse a stale invalid configuration.
        self._state = (dict(sorted(configs.items(), key=lambda item: (item[1].get('order',100),item[0]))), errors)

    @property
    def configs(self):
        return self._state[0]

    @property
    def errors(self):
        return self._state[1]

    def signature(self):
        return hashlib.sha256(json.dumps(self._state,sort_keys=True,separators=(',',':')).encode()).hexdigest()

    def get(self, provider):
        if provider not in self.configs: raise ValueError('无效元数据来源')
        return self.configs[provider]

    def ids(self):
        return [p for p,cfg in self.configs.items() if cfg.get('enabled',True)]

    def association_targets(self, providers):
        selected = set(providers)
        return [provider for provider in self.ids() if provider in selected]

    def field_ids(self, scope, field):
        return [p for p in self.ids() if self.supports(p,scope,field)]

    def metadata_source(self, provider):
        """Resolve a saved field source independently of the provider identity."""
        return self.configs.get(provider, {}).get('source', provider)

    def describe(self, scope=None, field=None, *, include_settings=False):
        return [dict(id=p,label=c['label'],source=self.metadata_source(p),enabled=c.get('enabled',True),
                     supported=sum(v is not None for m in c['mapping'].values() for v in m.values()),
                     supportsField=c['mapping'][scope].get(field) is not None if scope else True,
                     **({'settings': capability[0]} if include_settings and (capability := metadata_capability(c, 'settings')) else {}),
                     **{k:v for k,v in c.get('presentation',{}).items() if k in ('inputLabel','placeholder','sourceLabel','nativeSources','nativeLink','audioDetails','dateLabel','defaultForUnspecified','alwaysRefresh')})
                for p,c in self.configs.items()]

    def supports(self, provider, scope, field):
        return self.get(provider)['mapping'][scope].get(field) is not None



_REGISTRIES=WeakValueDictionary()
_LOCK=RLock()
_PROJECT_REGISTRY=None


def registry_for(provider_dir=None):
    global _PROJECT_REGISTRY
    if provider_dir is None:
        with _LOCK:
            if _PROJECT_REGISTRY is None:
                _PROJECT_REGISTRY=ProviderRegistry()
            return _PROJECT_REGISTRY
    key=str(Path(provider_dir).resolve())
    with _LOCK:
        registry=_REGISTRIES.get(key)
        if registry is None:
            registry=ProviderRegistry(key);_REGISTRIES[key]=registry
        return registry
