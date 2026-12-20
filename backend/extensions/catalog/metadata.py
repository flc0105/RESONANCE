"""Registry-driven catalog service shared by Metadata Manager and Organizer."""
import json
from threading import RLock
from contextvars import ContextVar
from contextlib import nullcontext
from inspect import signature
from urllib.parse import urlsplit, urljoin, urlencode, quote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from ..metadata_cache import MetadataCache
from .registry import registry_for
from .handlers import resolve_handler, create_adapter, metadata_capability
from .identifiers import cache_identity, cache_key, product_ref
from .mapping import album_fields, root, album_root, track_roots, resolve
from .results import CatalogError, failure
from .product_facts import ProductFacts, TrackMapping, product_preview, product_date
from ..contracts import SettingsAction

ERRORS=(OSError,ValueError,KeyError,TypeError,AttributeError,IndexError)
MAX_RESPONSE_BYTES=16*1024*1024


class SameOriginRedirect(HTTPRedirectHandler):
    def __init__(self, origin): self.origin=origin
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if origin_of(newurl)!=self.origin: raise CatalogError('network_error','无效重定向地址')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def origin_of(url):
    u=urlsplit(url)
    if u.scheme not in ('http','https') or not u.hostname or u.username is not None or u.password is not None:
        raise CatalogError('config_invalid','无效 API 地址')
    return (u.scheme,u.hostname,u.port or (443 if u.scheme=='https' else 80))


class HttpJsonProvider:
    """A simple single-request JSON adapter, not a workflow interpreter."""
    def __init__(self,cfg): self.cfg=cfg

    def request(self,op,value):
        api=self.cfg['api']; spec=api[op]; base=api['baseUrl'].rstrip('/')+'/'
        origin=origin_of(base)
        if origin[0]!='https' and not api.get('allowHttp',False): raise CatalogError('config_invalid','HTTP 连接需要明确启用')
        variable='$keyword' if op=='search' else '$id'
        url=urljoin(base,spec['path'].lstrip('/').replace(variable,quote(value,safe='')))
        if origin_of(url)!=origin: raise CatalogError('config_invalid','API 地址超出配置范围')
        def substitute(v): return v.replace(variable,value) if isinstance(v,str) else v
        params={k:substitute(v) for k,v in spec.get('params',{}).items()}
        if params: url+=('&' if '?' in url else '?')+urlencode(params,doseq=True)
        headers={'Accept':'application/json',**api.get('headers',{}),**spec.get('headers',{})}
        method=spec.get('method','GET').upper()
        if method not in ('GET','POST'): raise CatalogError('config_invalid','无效 API 请求方法')
        body=None
        if method=='POST':
            body=json.dumps({k:substitute(v) for k,v in spec.get('body',{}).items()}).encode();headers['Content-Type']='application/json'
        try:
            with build_opener(SameOriginRedirect(origin)).open(Request(url,data=body,headers=headers,method=method),timeout=min(90,max(1,api.get('timeout',30)))) as response:
                if origin_of(response.geturl())!=origin: raise CatalogError('network_error','无效重定向地址')
                raw=response.read(MAX_RESPONSE_BYTES+1)
        except HTTPError as exc:
            code='auth_required' if exc.code in (401,403) else 'product_not_found' if exc.code==404 else 'network_error'
            raise CatalogError(code,f'请求失败 ({exc.code})') from None
        if len(raw)>MAX_RESPONSE_BYTES: raise CatalogError('response_invalid','元数据超过大小限制')
        return raw.decode('utf-8-sig')

    def audio_spec(self):
        mapping = TrackMapping(self.cfg['matching']['remoteTrack'])
        fields = tuple(key for key in ('bits', 'rate', 'channels') if key in mapping.spec)
        return (lambda row: {key: mapping.value(row, key) for key in fields}) if fields else None

    def search(self,keyword):
        data=json.loads(self.request('search',keyword)); spec=self.cfg['api']['search']
        items=root(data,spec.get('items','$'),list); fields=spec['fields']; hits=[]
        for item in items:
            hit={k:resolve(rule,item) for k,rule in fields.items()}
            ref=hit.get('url') or hit.get('catalog')
            if ref is not None:
                hit['url']=str(ref);hits.append(hit)
        return hits

    def candidate(self,ref,*,raw=None,product=None):
        if raw is None: raw=self.request('metadata',ref)
        data=json.loads(raw); a=album_root(self.cfg,data); ts=track_roots(self.cfg,data)
        fields=self.cfg['api']['metadata'].get('fields',{})
        result={k:resolve(rule,a) for k,rule in fields.items()}
        if str(result.get('catalog',''))!=ref: raise CatalogError('response_invalid','商品身份不匹配')
        if product is not None: product.bind_native(raw, data)
        return product_preview(result, ts, TrackMapping(self.cfg['matching']['remoteTrack']),
                               url=ref, catalogs=[ref], raw=raw, filename=quote(ref,safe='')+'.json')


class OnlineMetadata:
    def __init__(self, data_dir=None):
        self.data_dir=data_dir
        self._adapters={}
        self._adapter_lock=RLock()
        self._product=ContextVar('catalog_product', default=None)
        self.cache=MetadataCache(data_dir) if data_dir is not None else None
        self.registry=registry_for(data_dir)

    def adapter(self, name):
        with self._adapter_lock:
            if name not in self._adapters:
                self._adapters[name]=create_adapter(name,self.data_dir)
            return self._adapters[name]

    def product_facts(self, cfg):
        """Facts for the current metadata handler invocation, or an independent product."""
        product = self._product.get()
        return product if product is not None and product.cfg is cfg else ProductFacts(cfg)

    def provider(self,params):
        provider=params.get('provider')
        if provider not in self.registry.ids(role=None): raise CatalogError('provider_disabled','请选择可用元数据来源')
        if self.registry.is_supplemental(provider):
            from .track_credits import TRACK_FIELDS
            field=params.get('field')
            scope,key=('track',TRACK_FIELDS[field]) if isinstance(field,str) and field in TRACK_FIELDS else ('album',field)
            if not isinstance(key,str) or key not in self.registry.get(provider)['mapping'][scope] or not self.registry.supports(provider,scope,key):
                raise CatalogError('field_unsupported','请选择支持的手动元数据字段')
        return provider

    def search(self,params,local=None):
        provider=self.provider(params); cfg=self.registry.get(provider)
        keyword=params.get('keyword')
        if not isinstance(keyword,str) or not keyword.strip() or len(keyword)>512: raise ValueError('请输入搜索关键词')
        try:
            handler=cfg.get('handlers',{}).get('search')
            if handler:
                return resolve_handler(handler)(self,cfg,keyword.strip(),local=local)
            adapter = HttpJsonProvider(cfg)
            hits = adapter.search(keyword.strip())
            if not local or not local.get('trackRows'):
                return hits
            from .release_match import search_product_match, unique_product_matches
            for hit in hits:
                try:
                    ref = product_ref(provider, hit['url'], self.registry)
                    evidence = dict(hit, catalogs=[ref])
                    def cached(product):
                        if self.cache is None:
                            return None
                        key = cache_key(provider, hit['url'], self.registry)
                        raw = self.cache.load(*key, limit=MAX_RESPONSE_BYTES)[0].decode('utf-8')
                        return adapter.candidate(ref, raw=raw, product=product)
                    if match := search_product_match(cfg, evidence, local, load_cached=cached, audio_spec=adapter.audio_spec()):
                        hit['match'] = match
                except Exception:
                    # An unusable identity or optional evidence does not invalidate search results.
                    continue
            return unique_product_matches(hits, local)
        except OSError as exc:
            status=failure(exc); raise CatalogError(status.reason,status.message) from None

    def settings(self, params):
        cfg = self.registry.get(params.get('provider'))
        capability = metadata_capability(cfg, 'settings')
        if not capability:
            raise CatalogError('config_invalid', '来源不提供连接设置')
        action = SettingsAction(params.get('action'))
        values = params.get('params', {})
        if not isinstance(values, dict):
            raise ValueError('请求格式错误，请重试。')
        return capability[1](self, action, values)

    def resource(self,provider,name,url,refresh=False,*,cache_only=False):
        cfg=self.registry.get(provider)
        guard=self.cache.using(*cache_identity(provider,url,self.registry)) if self.cache else nullcontext()
        with guard:
            return resolve_handler(cfg['handlers']['resources'][name])(self,cfg,url,refresh,cache_only)

    def project(self,result,params,*,cache_only=False,product=None):
        cfg=self.registry.get(params['provider'])
        product = ProductFacts.for_response(cfg, result['raw'], product)
        product.validate_roots()
        data = product.data
        field=params.get('field'); resources={}; errors={}
        rule=cfg['mapping']['album'].get(field)
        if isinstance(rule,dict) and 'resource' in rule:
            try:
                resource,origin=self.resource(cfg['id'],rule['resource'],result['url'],params.get('refresh') is True,cache_only=cache_only)
                resources[rule['resource']]=resource
                if origin=='online': result['cacheOrigin']='online'
            except ERRORS as exc: errors[field]=failure(exc)
        meta,status=album_fields(cfg,data,resources)
        status.update(errors)
        result.update(meta=meta,albumFieldResults=status)
        if field in cfg['mapping']['album']: result['fieldResult']=status[field]
        result['requestedField']=field
        return result

    def product_preview(self, params, local):
        """Native product and recording evidence for a local release."""
        from .track_credits import product_preview_evidence
        provider = self.provider(params)
        product = ProductFacts(self.registry.get(provider))
        linked = local.get('links', {}).get(provider)
        use_cache = bool(linked and product_ref(provider, params.get('url'), self.registry) == linked)
        result = self._load_product(params, local, product, use_cache=use_cache)
        result.update(product_preview_evidence(product, result, local['trackRows']))
        return result

    def candidate(self,params,local,*,cache_only=False,product=None):
        """Project editable fields only for consumers of external metadata."""
        cfg = self.registry.get(self.provider(params))
        product = product if product is not None and product.cfg is cfg else ProductFacts(cfg)
        result = self._load_product(params, local, product, cache_only=cache_only,
                                    use_cache=bool(params.get('field')))
        return self.project(result, params, cache_only=cache_only, product=product)

    def _load_product(self, params, local, product, *, use_cache, cache_only=False):
        """Get a native release independently of editable metadata declarations."""
        cfg = product.cfg
        provider, url = cfg['id'], params.get('url')
        handler = cfg.get('handlers', {}).get('metadata')
        ref = product_ref(provider, url, self.registry)
        def fetch(**kwargs):
            if handler:
                method = resolve_handler(handler)
                token = self._product.set(product)
                try:
                    result = method(self,cfg,url,local,**kwargs)
                except TypeError:
                    # Distinguish a bad registered call contract from malformed response data.
                    try:
                        call_signature = signature(method)
                    except (TypeError, ValueError):
                        pass
                    else:
                        try:
                            call_signature.bind(self,cfg,url,local,**kwargs)
                        except TypeError as exc:
                            raise CatalogError('config_invalid', f'{handler}: {exc}') from exc
                    raise
                finally:
                    self._product.reset(token)
            else:
                adapter = HttpJsonProvider(cfg)
                result = adapter.candidate(ref, product=product, **kwargs)
                try:
                    from .release_match import product_match
                    if match := product_match(cfg, result, local, audio_spec=adapter.audio_spec(), product=product):
                        result['match'] = match
                except Exception:
                    # Optional match evidence cannot prevent the field/diagnostic consumers
                    # from reporting their own capability failures.
                    pass
            product.bind(result['raw']).validate_roots()
            return result
        try:
            with (self.cache.using(*cache_identity(provider,url,self.registry)) if self.cache else nullcontext()):
                if cfg['identity'].get('managedCache'):
                    result=fetch(refresh=params.get('refresh') is True,**({'cache_only':True} if cache_only else {}))
                elif not self.cache:
                    if cache_only: raise FileNotFoundError('没有元数据缓存')
                    result=fetch()
                else:
                    key=cache_key(provider,url,self.registry); result=None
                    if use_cache and not params.get('refresh'):
                        try:
                            result=fetch(raw=self.cache.load(*key,limit=MAX_RESPONSE_BYTES)[0].decode('utf-8'))
                            result['cacheOrigin']='cache'
                        except FileNotFoundError:
                            if cache_only: raise
                            result=None
                        except CatalogError as exc:
                            if exc.code == 'config_invalid' or cache_only: raise
                            result=None
                        except ERRORS as exc:
                            if cache_only:
                                raise CatalogError('response_invalid', f'元数据缓存读取失败：{exc}') from exc
                            result=None
                    if result is None:
                        if cache_only: raise FileNotFoundError('没有对应的元数据缓存')
                        result=fetch()
                        self.cache.save(*key,result['raw']);result['cacheOrigin']='online'
                return dict(result, date=product_date(result.get('date')))
        except CatalogError: raise
        except OSError as exc:
            status=failure(exc); raise CatalogError(status.reason,status.message) from None
        except (KeyError,TypeError,AttributeError,IndexError) as exc: raise CatalogError('response_invalid',f'元数据格式异常：{exc}') from None
