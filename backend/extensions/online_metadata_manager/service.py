"""Online metadata editing and source profile, independent of directory organization."""
from . import repository as repo
import json
from collections import defaultdict
from threading import RLock
from pathlib import Path
from ..catalog.results import CatalogError, field_result, failure, FieldStatus, wire_results
from backend.core.json_store import atomic_json
from backend.library.local_music import LocalRelease
from backend.metadata.contract import TAG_SOURCE, keys
from backend.metadata.effective import album_tags, can_read_tags, track_tags
from backend.metadata.album import save_identifiers, save_meta
from backend.metadata.read import identifiers_for
from backend.metadata.read import album as get_meta
from backend.metadata.track import album_rows, empty_field_value
from ..catalog.metadata import OnlineMetadata
from ..catalog.product_facts import ProductFacts, cached_product_summary
from ..catalog.contracts import MetadataAction
from ..contracts import SettingsAction
from ..catalog.track_credits import match as match_track_metadata, isrc_preview, TRACK_FIELDS
from ..catalog.identifiers import product_ref, links_from_identifiers, normalize_links
from ..catalog.registry import ID

POLICY_PRESET = json.loads(Path(__file__).with_name('source-policy.json').read_text(encoding='utf-8'))
FIELD_KEYS = {scope: keys(scope) for scope in ('album', 'track')}


def validate_profile(profile):
    if not isinstance(profile, dict) or set(profile) != set(FIELD_KEYS):
        raise ValueError('无效来源获取规范')
    for scope, fields in FIELD_KEYS.items():
        values = profile[scope]
        if not isinstance(values, dict):
            raise ValueError('无效来源获取规范字段')
        for key in fields:
            providers = values.get(key, POLICY_PRESET[scope].get(key, []))
            if (not isinstance(providers, list) or
                any(not isinstance(v, str) or not ID.fullmatch(v) or v == 'custom' or (v == TAG_SOURCE and not can_read_tags(scope, key)) for v in providers) or
                len(set(providers)) != len(providers)):
                raise ValueError('无效来源获取规范来源')
    return {scope: {key: profile[scope].get(key, POLICY_PRESET[scope].get(key, [])) for key in fields}
            for scope, fields in FIELD_KEYS.items()}


class MetadataManager:
    def __init__(self, library):
        self.library = library
        self.lock = RLock()
        self.policy_path = library.data / 'extensions' / 'metadata-manager' / 'source-policy.json'
        if not self.policy_path.exists():
            atomic_json(self.policy_path, POLICY_PRESET)
        self.metadata = OnlineMetadata(library.data)
        self.actions = {SettingsAction.GET: self.get_settings, SettingsAction.SAVE: self.save_settings, MetadataAction.PROVIDERS_RELOAD: self.reload_providers,
                        MetadataAction.CONTEXT: self.metadata_context, MetadataAction.ASSOCIATE: self.associate_metadata, MetadataAction.SAVE: self.save_metadata, MetadataAction.SEARCH: self.search_metadata, MetadataAction.FETCH: self.fetch_metadata, MetadataAction.BATCH: self.batch_metadata,
                        MetadataAction.FILL_LIST: self.fill_list, MetadataAction.FILL_PREVIEW: self.fill_preview, MetadataAction.FILL_APPLY: self.fill_apply,
                        MetadataAction.CACHE_LIST: self.cache_list, MetadataAction.CACHE_CLEAN: self.cache_clean,
                        MetadataAction.PROVIDER_SETTINGS: self.metadata.settings}

    def close(self):
        pass  # Registry drains synchronous requests before closing.

    def policy(self):
        profile=validate_profile(json.loads(self.policy_path.read_text(encoding='utf-8')))
        # Supplemental providers stay outside the core source policy, even in an edited policy file.
        registry=self.metadata.registry
        return {scope:{field:[p for p in providers if not registry.is_supplemental(p)]
                       for field,providers in fields.items()} for scope,fields in profile.items()}

    def reload_providers(self, params):
        with self.lock:
            self.metadata.registry.reload()
        return self.get_settings({})

    def get_settings(self, params):
        with self.lock:
            profile = self.policy()
            registry = self.metadata.registry
            field_providers = {scope: {field: [p for p in registry.ids() if registry.supports(p, scope, field)] + ([TAG_SOURCE] if can_read_tags(scope, field) else [])
                                      for field in fields} for scope, fields in FIELD_KEYS.items()}
            details = registry.describe(role=None, include_settings=True)
            return {'profile': profile, 'fieldProviders': field_providers,
                    'factoryProfile': validate_profile(POLICY_PRESET), 'providerDetails': details, 'providerPath': str(registry.path), 'providerErrors': dict(registry.errors)}

    def save_settings(self, params):
        with self.lock:
            profile=validate_profile(params.get('profile'))
            if any(self.metadata.registry.is_supplemental(p) for fields in profile.values() for providers in fields.values() for p in providers):
                raise ValueError('仅手动来源不能加入来源获取规范')
            stored = json.loads(self.policy_path.read_text(encoding='utf-8'))
            validate_profile(stored)
            atomic_json(self.policy_path, {scope: {**stored[scope], **values} for scope, values in profile.items()})
        return self.get_settings({})

    def providers(self, params):
        field = params.get('field')
        if field == 'identifiers':
            return self.metadata.registry.ids()
        scope, key = ('track', TRACK_FIELDS[field]) if isinstance(field,str) and field in TRACK_FIELDS else ('album', field)
        if not isinstance(key,str) or key not in FIELD_KEYS[scope]:
            raise ValueError('无效元数据字段')
        registry = self.metadata.registry
        providers = registry.field_ids(scope, key)
        if scope == 'track' and key == 'credits':
            providers = [p for p in providers if registry.supports(p, scope, key)]
        return providers + ([TAG_SOURCE] if TAG_SOURCE in self.policy()[scope][key] else [])

    def check_provider(self, params):
        provider = params.get('provider')
        if provider not in self.providers(params):
            raise ValueError('请选择元数据来源')

    def metadata_context(self,params, *, include_tracks=False):
        album_id=params.get('albumId')
        if not isinstance(album_id,str) or not album_id:
            raise ValueError('请选择专辑')
        providers=self.providers(params)
        with self.library.database.connect() as c:
            identifiers=identifiers_for(c,album_id)
            links=links_from_identifiers(identifiers,self.metadata.registry)
            rows=repo.metadata_context_rows(c,album_id)
            if not rows and repo.hidden_album(c,album_id): raise KeyError('专辑不存在')
            if not rows and params.get('field') == 'identifiers' and not include_tracks:
                old=repo.stored_release(c,album_id)
            else: old=None
            stored_details={}
            if params.get('field') == 'identifiers' and not include_tracks:
                saved=get_meta(c,album_id)
                for p in identifiers:
                    if rows and p in providers: continue
                    fields=[k for k,v in saved['sources'].items() if v==p and k in saved['meta']]
                    summary=cached_product_summary(self.metadata,p,links[p]) if p in links else {}
                    stored_details[p]=dict(summary,fields=fields)
        if not rows and (params.get('field') != 'identifiers' or include_tracks or not identifiers): raise KeyError('专辑不存在')
        release=LocalRelease(rows[0]['albumartist'] if rows else (old['albumartist'] if old else ''),
                             rows[0]['album'] if rows else (old['album'] if old else params.get('name','')))
        for row in rows: release.add(row)
        result=release.context(include_tracks=include_tracks)
        links={p:ref for p,ref in links.items() if not self.metadata.registry.is_supplemental(p) or p in providers}
        result.update(links=links,providers=providers,registrySignature=self.metadata.registry.signature(),identifiers=identifiers)
        if params.get('field') != 'identifiers':
            field = params['field']
            scope, key = ('track', TRACK_FIELDS[field]) if field in TRACK_FIELDS else ('album', field)
            order = self.policy()[scope][key]
            result['preferredProvider'] = next((p for p in order if p in result['providers'] and (p == TAG_SOURCE or self.metadata.registry.supports(p, scope, key))), '')
            result['providerDetails']=self.metadata.registry.describe(scope,key)
            if TAG_SOURCE in providers:
                result['providerDetails'].append(dict(id=TAG_SOURCE, label='标签', enabled=True, supportsField=True, localSource=True))
        else:
            result['providerDetails']=[p for p in self.metadata.registry.describe(role=None) if p['id'] in providers or p['id'] in identifiers]
            result['storedOnlyProviders']=[p for p in identifiers if not rows or p not in providers]
            if stored_details: result['storedOnlyDetails']=stored_details
            if not rows: result['providers']=[]
        return result

    def associate_metadata(self, params):
        changes = params.get('links')
        album_id = params.get('albumId')
        if not isinstance(album_id, str) or not album_id:
            raise ValueError('请选择专辑')
        if not isinstance(changes, dict) or not changes:
            raise ValueError('无效平台商品关联')
        registry = self.metadata.registry
        with self.library.database.connect() as c:
            current = identifiers_for(c, album_id)
        additions = {p: ref for p, ref in changes.items() if ref is not None}
        removals = {p: None for p, ref in changes.items() if ref is None}
        if set(additions) - set(self.providers({'field': 'identifiers'})) or set(removals) - (set(current) | set(self.providers({'field': 'identifiers'}))):
            raise ValueError('无效平台商品关联')
        records = {**normalize_links(additions, registry), **removals}
        expected = params.get('expectedIdentifiers')
        identifiers = save_identifiers(self.library, album_id, records, expected=current if expected is None else expected)
        links = links_from_identifiers(identifiers, registry)
        return {'association': True, 'links': {provider: links.get(provider) for provider in changes}, 'identifiers': identifiers}

    def save_metadata(self, params):
        """Commit adopted online fields and canonical product evidence together."""
        album_id = params.get('albumId')
        if not isinstance(album_id, str) or not album_id:
            raise ValueError('请选择专辑')
        changes = params.get('links')
        if not isinstance(changes, dict) or not changes or any(ref is None for ref in changes.values()):
            raise ValueError('无效平台商品关联')
        records = normalize_links(changes, self.metadata.registry)
        return save_meta(self.library, album_id, params.get('meta'), params.get('sources'), params.get('track_changes'), records,
                         clear_tracks=params.get('clear_tracks', False), expected_identifiers=params.get('expected_identifiers'), remove=params.get('remove'))

    def search_metadata(self,params):
        self.check_provider(params)
        if params['provider'] == TAG_SOURCE:
            raise ValueError('标签来源无需搜索商品')
        local=self.metadata_context(params, include_tracks=True)
        return self.metadata.search(params,local)

    def fetch_metadata(self,params):
        self.check_provider(params)
        if params['provider'] == TAG_SOURCE:
            local = self.metadata_context(params, include_tracks=True)
            field = params['field']
            scope = 'track' if field in TRACK_FIELDS else 'album'
            return wire_results(self.tag_candidate(field, self.tag_values(scope, local['trackRows']), local['trackRows']))
        product = ProductFacts(self.metadata.registry.get(params['provider']))
        result = self._fetch(params, self.metadata_context(params, include_tracks=True), product=product)
        with self.library.database.connect() as c:
            result.update(isrc_preview(self.metadata, params['provider'], result,
                                       album_rows(c, params['albumId']), product=product))
        return wire_results(result)

    def _fetch(self, params, local, candidate=None, *, cache_only=False, product=None):
        registry=self.metadata.registry; provider=params['provider']; cfg=registry.get(provider)
        result = self.metadata.candidate(params, local, cache_only=cache_only, product=product) if candidate is None else self.metadata.project(dict(candidate), params, cache_only=cache_only, product=product)
        if params.get('field') == 'identifiers':
            result['productRef'] = product_ref(provider,result['url'],registry)
        field = TRACK_FIELDS.get(params.get('field')) if isinstance(params.get('field'), str) else None
        if field:
            rule=cfg['mapping']['track'][field]; resource=None; resource_error=None
            if isinstance(rule,dict) and 'resource' in rule:
                try:
                    resource,origin=self.metadata.resource(provider,rule['resource'],result['url'],params.get('refresh') is True,cache_only=cache_only)
                    if origin=='online': result['cacheOrigin']='online'
                except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError) as exc:
                    resource_error=failure(exc)
            with self.library.database.connect() as c:
                rows=album_rows(c,params.get('albumId'))
                credits=match_track_metadata(provider,result,rows,self.library.artists.rules.protected,field=field,registry=registry,resource=resource,product=product)
                if resource_error:
                    for row in credits:
                        if row['matched']: row.update({field:empty_field_value(field), 'fieldResult':resource_error})
                result['trackCredits']=credits
                result['trackField']=params['field']
            result['trackFieldSupported']=rule is not None
            if rule is None: result['fieldResult']=field_result(FieldStatus.UNSUPPORTED,reason='field_unsupported',message='该来源不支持此字段')
            elif resource_error: result['fieldResult']=resource_error
            elif any(r['fieldResult'].status is FieldStatus.AVAILABLE for r in credits): result['fieldResult']=field_result(FieldStatus.AVAILABLE)
            elif any(r['fieldResult'].status is FieldStatus.UNAVAILABLE for r in credits): result['fieldResult']=field_result(FieldStatus.UNAVAILABLE,reason='track_values_unavailable',message='部分曲目获取失败')
            else: result['fieldResult']=field_result(FieldStatus.MISSING,reason='field_empty',message='该商品暂无此信息')
        result['requestedField']=params.get('field')
        result['registrySignature']=registry.signature()
        return result


    def tag_values(self, scope, rows):
        if scope == 'album':
            return album_tags(rows)
        protected = self.library.artists.rules.protected
        return {row['id']: track_tags(row, protected) for row in rows}

    def tag_candidate(self, field, values, rows):
        """Return the standard field outcome for original tags, without a product identity."""
        def outcome(value):
            return field_result(FieldStatus.AVAILABLE, value) if value else field_result(FieldStatus.MISSING, reason='field_empty', message='原始标签暂无此信息')
        result = dict(requestedField=field, registrySignature=self.metadata.registry.signature(), meta={}, url=None)
        if field in TRACK_FIELDS:
            key = TRACK_FIELDS[field]
            credits = []
            for row in rows:
                value = values[row['id']].get(key, [])
                # Missing tags are not evidence for clearing a saved overlay.
                credits.append(dict(id=row['id'], title=row['title'], disc=row['disc'], track=row['track'],
                                    matched=bool(value), fieldResult=outcome(value), **{key:value}))
            result.update(trackCredits=credits, trackField=field, trackFieldSupported=True,
                          fieldResult=field_result(FieldStatus.AVAILABLE) if any(row['matched'] for row in credits) else outcome(None))
        else:
            value = values.get(field)
            result.update(meta={field:value} if value else {}, albumFieldResults={field:outcome(value)}, fieldResult=outcome(value))
        return result

    def batch_metadata(self, params, **kwargs):
        return wire_results(self._batch_metadata(params, **kwargs))

    def _batch_metadata(self, params, *, cache_only=False, cached_candidates=None, cached_failures=None, profile=None, only_fields=None, products=None):
        """Read confirmed products only; return candidates without saving overlays."""
        scope = params.get('scope')
        if scope not in ('album', 'track'):
            raise ValueError('无效元数据获取范围')
        local = self.metadata_context(dict(params, field='identifiers'), include_tracks=True)
        profile = profile if profile is not None else self.policy()
        actions = {key: action for action, key in TRACK_FIELDS.items()} if scope == 'track' else {}
        fields = [(actions.get(key, key), [p for p in profile[scope][key] if not self.metadata.registry.is_supplemental(p)]) for key in FIELD_KEYS[scope]]
        if only_fields is not None:
            fields = [(f, p) for f, p in fields if f in only_fields]
        pending = params.get('pendingLinks', {})
        if not isinstance(pending, dict):
            raise ValueError('无效平台商品关联')
        pending={p:v for p,v in pending.items() if not self.metadata.registry.is_supplemental(p)}
        if set(pending) - set(self.metadata.registry.ids()):
            raise ValueError('无效平台商品关联')
        refs = dict(local['links'])
        for provider, value in pending.items():
            refs[provider] = product_ref(provider, value,self.metadata.registry) if value is not None else None
        needed = dict.fromkeys(p for field, providers in fields for p in providers
                               if p in self.metadata.registry.ids()
                               and self.metadata.registry.supports(p,scope,TRACK_FIELDS.get(field,field) if scope=='track' else field))
        unlinked = [p for p in needed if not refs.get(p)]
        tag_fields = [field for field, providers in fields if TAG_SOURCE in providers]
        tags = self.tag_values(scope, local['trackRows']) if tag_fields else {}
        tag_candidates = {field:self.tag_candidate(field, tags, local['trackRows']) for field in tag_fields}
        has_tags = any(data['fieldResult'].status is FieldStatus.AVAILABLE for data in tag_candidates.values())
        if not cache_only and unlinked and len(unlinked) == len(needed) and not has_tags:
            return dict(results={}, missing={}, missingProviders=unlinked)
        resolved, failures = {}, {}
        products = {} if products is None else products
        errors = (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError)

        def resolve(provider):
            if provider in failures:
                raise failures[provider]
            if provider in resolved:
                return resolved[provider]
            try:
                if not refs.get(provider):
                    raise ValueError('未关联平台商品')
                if cache_only:
                    if provider not in (cached_candidates or {}):
                        raise ValueError('没有可用的元数据缓存')
                    candidate = cached_candidates[provider]
                else:
                    product = products[provider] = ProductFacts(self.metadata.registry.get(provider))
                    candidate = self.metadata.candidate(dict(provider=provider, field='identifiers', url=refs[provider]), local, product=product)
                resolved[provider] = candidate
                return candidate
            except errors as exc:
                failures[provider] = exc
                raise

        results, missing, attempts = {}, {}, defaultdict(list)

        def note(field, provider, reason, status=FieldStatus.UNAVAILABLE, code=None):
            if cache_only:
                attempts[field].append(dict(provider=provider, reason=reason, status=status.value, code=code))

        for field, providers in fields:
            track_rows = {}
            for provider in providers:
                key=TRACK_FIELDS.get(field,field) if scope=='track' else field
                registry=self.metadata.registry
                if provider == TAG_SOURCE:
                    data = tag_candidates[field]
                elif provider not in registry.ids():
                    reason = '来源已停用或未注册' if provider in registry.configs or provider not in local['identifiers'] else '来源配置不可用或未注册'
                    note(field,provider,reason,FieldStatus.UNAVAILABLE,'config_invalid' if provider not in registry.configs and provider in local['identifiers'] else 'provider_disabled')
                    missing[field]=f'{provider}：{reason}'
                    continue
                if provider != TAG_SOURCE:
                    if not registry.supports(provider,scope,key):
                        note(field,provider,'该来源不支持此字段',FieldStatus.UNSUPPORTED,'field_unsupported')
                        missing[field]=f'{provider}：该来源不支持此字段'
                        continue
                    if not refs.get(provider):
                        missing[field] = f'{provider}：未关联平台商品'
                        note(field, provider, '未关联商品',FieldStatus.UNAVAILABLE,'not_linked')
                        # Skip unavailable platforms and try the next configured source.
                        continue
                    if cache_only and provider not in (cached_candidates or {}):
                        state=(cached_failures or {}).get(provider) or field_result(FieldStatus.UNAVAILABLE,reason='cache_missing',message='缺少可用缓存')
                        missing[field] = f"{provider}：{state.message}"
                        note(field,provider,state.message,state.status,state.reason)
                        continue
                try:
                    if provider != TAG_SOURCE:
                        candidate = resolve(provider)
                        cfg = registry.get(provider)
                        product = products[provider] = ProductFacts.for_response(cfg, candidate['raw'], products.get(provider))
                        data = self._fetch(dict(albumId=params['albumId'], field=field, provider=provider, url=candidate['url']), local, candidate, product=product, cache_only=cache_only)
                    key = TRACK_FIELDS.get(field)
                    field_status=data.get('fieldResult')
                    if field_status and field_status.status is FieldStatus.UNSUPPORTED:
                        note(field,provider,'该来源不支持此字段',FieldStatus.UNSUPPORTED,'field_unsupported')
                        missing[field]=f'{provider}：该来源不支持此字段'
                        continue
                    if key:
                        credits = data['trackCredits']
                        if provider == TAG_SOURCE and not any(row['fieldResult'].status is FieldStatus.AVAILABLE for row in credits):
                            note(field,provider,'原始标签暂无此信息',FieldStatus.MISSING,'field_empty')
                            continue
                        if field not in results:
                            results[field] = dict(source=provider, productRef=data['url'], trackCredits=[])
                        for row in credits:
                            prior = track_rows.get(row['id'])
                            if provider == TAG_SOURCE and prior is not None and not row['matched']:
                                continue
                            if prior is None or prior['fieldResult'].status is FieldStatus.MISSING:
                                track_rows[row['id']] = dict(row, source=provider, productRef=data['url'])
                        results[field]['trackCredits'] = list(track_rows.values())
                        missing.pop(field, None)
                        if not any(row['fieldResult'].status is FieldStatus.MISSING for row in track_rows.values()):
                            break
                        continue
                    elif data['meta'].get(field):
                        results[field] = dict(source=provider, productRef=data['url'], meta={field: data['meta'][field]})
                        missing.pop(field, None)
                        break
                    if field_status and field_status.status is FieldStatus.UNAVAILABLE:
                        note(field,provider,field_status.message or '获取失败',FieldStatus.UNAVAILABLE,field_status.reason)
                        missing[field]=field_status.message or '获取失败'
                        break
                    note(field, provider, '原始标签暂无此信息' if provider == TAG_SOURCE else '该商品暂无此信息',FieldStatus.MISSING,'field_empty')
                except errors as exc:
                    status=failure(exc)
                    note(field, provider, str(exc),status.status,status.reason)
                    missing[field] = f'{provider}：{exc}'
                    for row in track_rows.values():
                        if row['fieldResult'].status is FieldStatus.MISSING:
                            row.update(source=provider, productRef=refs.get(provider), fieldResult=status)
                    break  # Only a confirmed product with an absent field permits fallback.
            else:
                missing.setdefault(field, '暂无此信息')
            if field in results:
                missing.pop(field, None)
        if cache_only:
            return dict(results=results, missing=missing, missingAttempts=dict(attempts))
        # Interactive one-click acquisition uses the same original-tag comparison as
        # product adoption, once per actually selected provider (not failed fallbacks).
        used = set()
        for field, result in results.items():
            if 'trackCredits' in result:
                key = TRACK_FIELDS[field]
                used.update(row['source'] for row in result['trackCredits']
                            if row['matched'] and (
                                (row['fieldResult'].status is FieldStatus.AVAILABLE and row.get(key)) or
                                (row['fieldResult'].status is FieldStatus.MISSING and key not in ('copyright', 'release_date', 'credits'))))
            else:
                used.add(result['source'])
        conflicts = []
        if used:
            with self.library.database.connect() as c:
                rows = album_rows(c, params['albumId'])
            for provider, candidate in resolved.items():
                if provider in used:
                    preview = isrc_preview(self.metadata, provider, candidate, rows, product=products.get(provider))
                    conflicts.extend(dict(row, provider=provider) for row in preview.get('isrcConflicts', []))
        return dict(results=results, missing=missing, isrcConflicts=conflicts, **({} if cache_only else {'identifiers':local['identifiers'],'providerLabels':{p['id']:p.get('sourceLabel') or p['label'] for p in local['providerDetails']}}))

    def fill_list(self, params):
        from .batch_fill import list_albums
        with self.lock: return list_albums(self, params)

    def fill_preview(self, params):
        from .batch_fill import preview
        with self.lock: return preview(self, params)

    def fill_apply(self, params):
        from .batch_fill import apply
        return apply(self, params)

    def cache_list(self, params):
        from ..catalog.cache_maintenance import list_products
        with self.lock: return list_products(self.metadata, self.library.database)

    def cache_clean(self, params):
        from ..catalog.cache_maintenance import clean_products
        with self.library.lock, self.lock:
            return clean_products(self.metadata, self.library.database, params)


create = MetadataManager
