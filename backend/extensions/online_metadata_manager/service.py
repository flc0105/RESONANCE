"""Online metadata editing and source profile, independent of directory organization."""
from . import repository as repo
from collections import defaultdict
from threading import RLock
from ..catalog.results import CatalogError, field_result, failure, FieldStatus, wire_results
from backend.library.local_music import LocalRelease
from backend.metadata.contract import TAG_SOURCE, TRACK_ACTIONS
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
from .source_policy import SourcePolicy, FIELD_KEYS


class MetadataManager:
    def __init__(self, library, *, policy_path=None, registry=None):
        self.library = library
        self.lock = RLock()
        self.metadata = OnlineMetadata(library.data, registry=registry)
        self.source_policy = SourcePolicy(self.metadata.registry, policy_path)
        self.policy_path = self.source_policy.path
        self.actions = {SettingsAction.GET: self.get_settings, SettingsAction.SAVE: self.save_settings, MetadataAction.PROVIDERS_RELOAD: self.reload_providers,
                        MetadataAction.CONTEXT: self.metadata_context, MetadataAction.ASSOCIATE: self.associate_metadata, MetadataAction.SAVE: self.save_metadata, MetadataAction.SEARCH: self.search_metadata, MetadataAction.FETCH: self.fetch_metadata, MetadataAction.BATCH: self.batch_metadata,
                        MetadataAction.FIELD_CANDIDATES: self.field_candidates,
                        MetadataAction.FILL_LIST: self.fill_list, MetadataAction.FILL_PREVIEW: self.fill_preview, MetadataAction.FILL_APPLY: self.fill_apply,
                        MetadataAction.CACHE_LIST: self.cache_list, MetadataAction.CACHE_CLEAN: self.cache_clean,
                        MetadataAction.PROVIDER_SETTINGS: self.metadata.settings}

    def close(self):
        pass  # Registry drains synchronous requests before closing.

    def policy(self):
        return self.source_policy.read()

    def reload_providers(self, params):
        with self.lock:
            self.metadata.registry.reload()
        return self.get_settings({})

    def get_settings(self, params):
        with self.lock:
            profile = self.policy()
            registry = self.metadata.registry
            field_providers = {scope: {field: registry.field_ids(scope, field) + ([TAG_SOURCE] if can_read_tags(scope, field) else [])
                                         for field in fields}
                               for scope, fields in FIELD_KEYS.items()}
            details = registry.describe(include_settings=True)
            return {'profile': profile, 'fieldProviders': field_providers,
                    'providerDetails': details, 'providerPath': str(registry.path), 'policyPath': str(self.policy_path),
                    'providerErrors': dict(registry.errors)}

    def save_settings(self, params):
        with self.lock:
            self.source_policy.save(params.get('profile'))
        return self.get_settings({})

    def providers(self, params):
        field = params.get('field')
        if field == 'identifiers':
            return self.source_policy.association_targets()
        scope, key = ('track', TRACK_FIELDS[field]) if isinstance(field,str) and field in TRACK_FIELDS else ('album', field)
        if not isinstance(key,str) or key not in FIELD_KEYS[scope]:
            raise ValueError('无效元数据字段')
        providers = self.metadata.registry.ids()
        return providers + ([TAG_SOURCE] if can_read_tags(scope, key) else [])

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
            for provider, cfg in self.metadata.registry.configs.items():
                linked = cfg.get('presentation', {}).get('linkedProvider')
                if linked and provider not in links and linked in links:
                    links[provider] = links[linked]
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
        if params.get('field') != 'identifiers':
            links = {provider: ref for provider, ref in links.items() if provider in providers}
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
            result['providerDetails']=[p for p in self.metadata.registry.describe() if p['id'] in providers or p['id'] in identifiers]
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
        registry = self.metadata.registry
        identity_changes = {provider: ref for provider, ref in changes.items() if provider in registry.ids()}
        records = normalize_links(identity_changes, registry) if identity_changes else {}
        def source_name(value):
            source = registry.metadata_source(value)
            if source != value:
                return source
            return registry.configs.get(value, {}).get('presentation', {}).get('sourceLabel', value)
        sources = {key: source_name(value) for key, value in (params.get('sources') or {}).items()}
        track_changes = []
        for change in params.get('track_changes') or []:
            item = dict(change)
            item['sources'] = {key: source_name(value) for key, value in (change.get('sources') or {}).items()}
            track_changes.append(item)
        return save_meta(self.library, album_id, params.get('meta'), sources, track_changes, records,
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
        local = self.metadata_context(params, include_tracks=True)
        if not params.get('url'):
            cfg = self.metadata.registry.get(params['provider'])
            linked = cfg.get('presentation', {}).get('linkedProvider')
            if linked and linked in local.get('links', {}):
                params = dict(params, url=local['links'][linked])
        product = ProductFacts(self.metadata.registry.get(params['provider']))
        result = self._fetch(params, local, product=product)
        with self.library.database.connect() as c:
            result.update(isrc_preview(self.metadata, params['provider'], result,
                                       album_rows(c, params['albumId']), product=product))
        return wire_results(result)

    def field_candidates(self, params):
        """Return nonempty values from linked providers and declared local tags."""
        scope, key = params.get('scope'), params.get('field')
        if scope not in ('album', 'track') or not isinstance(key, str) or key not in FIELD_KEYS[scope]:
            raise ValueError('无效元数据字段')
        action = TRACK_ACTIONS[key] if scope == 'track' else key
        local = self.metadata_context(dict(params, field=action), include_tracks=True)
        pending = params.get('pendingLinks', {})
        if not isinstance(pending, dict):
            raise ValueError('无效平台商品关联')
        if set(pending) - set(self.metadata.registry.ids()):
            raise ValueError('无效平台商品关联')
        records = dict(local['identifiers'])
        for provider, record in normalize_links(pending, self.metadata.registry).items():
            if record is None:
                records.pop(provider, None)
            else:
                records[provider] = record
        links = links_from_identifiers(records, self.metadata.registry)
        candidates = {}
        failures = {}
        if can_read_tags(scope, key):
            tagged = self.tag_values(scope, local['trackRows'])
            value = tagged.get(key) if scope == 'album' else {
                tid: fields[key] for tid, fields in tagged.items() if fields.get(key)}
            if value:
                candidates[TAG_SOURCE] = value
        registry = self.metadata.registry
        for provider in registry.field_ids(scope, key):
            url = links.get(provider)
            if not url:
                linked = registry.get(provider).get('presentation', {}).get('linkedProvider')
                url = links.get(linked) if linked else None
            if not url:
                continue
            try:
                result = self.fetch_metadata(dict(albumId=params['albumId'], field=action, provider=provider, url=url))
                if scope == 'album':
                    value = result.get('meta', {}).get(key)
                else:
                    value = {row['id']: row[key] for row in result.get('trackCredits', [])
                             if row.get('matched') and row.get('fieldResult', {}).get('status') == FieldStatus.AVAILABLE.value and row.get(key)}
                if value:
                    candidates[provider] = value
            except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
                failures[provider] = failure(exc).message
        return dict(scope=scope, field=key, candidates=candidates, failures=failures)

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
        fields = [(actions.get(key, key), profile[scope][key]) for key in FIELD_KEYS[scope]]
        if only_fields is not None:
            fields = [(f, p) for f, p in fields if f in only_fields]
        pending = params.get('pendingLinks', {})
        if not isinstance(pending, dict):
            raise ValueError('无效平台商品关联')
        if set(pending) - set(self.source_policy.association_targets(profile)):
            raise ValueError('无效平台商品关联')
        records = dict(local['identifiers'])
        for provider, record in normalize_links(pending, self.metadata.registry).items():
            if record is None:
                records.pop(provider, None)
            else:
                records[provider] = record
        refs = links_from_identifiers(records, self.metadata.registry)
        needed = dict.fromkeys(p for field, providers in fields for p in providers
                               if p in self.metadata.registry.ids()
                               and self.metadata.registry.supports(p,scope,TRACK_FIELDS.get(field,field) if scope=='track' else field))
        unlinked = [p for p in needed if not refs.get(p)]
        tag_fields = [field for field, providers in fields if TAG_SOURCE in providers]
        tags = self.tag_values(scope, local['trackRows']) if tag_fields else {}
        tag_candidates = {field:self.tag_candidate(field, tags, local['trackRows']) for field in tag_fields}
        has_tags = any(data['fieldResult'].status is FieldStatus.AVAILABLE for data in tag_candidates.values())
        if not cache_only and unlinked and len(unlinked) == len(needed) and not has_tags:
            return dict(results={}, missing={}, missingProviders=self.metadata.registry.association_targets(unlinked))
        registry = self.metadata.registry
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
        return dict(results=results, missing=missing, isrcConflicts=conflicts, identifiers=local['identifiers'],
                    providerLabels={p['id']:p.get('sourceLabel') or p['label'] for p in local['providerDetails']},
                    providerSources={provider:registry.metadata_source(provider) for provider in used})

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
