"""Preview and fill only missing metadata using confirmed, cached catalog products."""
from . import repository as repo
from backend.metadata import repository as metadata_repo
import hashlib
import json
from backend.metadata import album as album_meta, track as track_meta, effective as effective_metadata
from backend.metadata.contract import TAG_SOURCE, TAG_RECOMMENDATIONS
from ..catalog.track_credits import TRACK_FIELDS, cached_isrc_comparison
from ..catalog.product_facts import ProductFacts
from ..catalog.handlers import metadata_capability
from ..catalog.results import failure, field_result, FieldStatus
from ..catalog.identifiers import links_from_identifiers
from .service import FIELD_KEYS

ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError)


def selection(params):
    fields = params.get('fields', {s: list(v) for s, v in FIELD_KEYS.items()})
    if not isinstance(fields, dict) or set(fields) != set(FIELD_KEYS):
        raise ValueError('无效补全范围')
    result = {}
    for scope, allowed in FIELD_KEYS.items():
        keys = fields[scope]
        if not isinstance(keys, list) or any(not isinstance(k, str) or k not in allowed for k in keys) or len(set(keys)) != len(keys):
            raise ValueError('无效补全字段')
        result[scope] = [k for k in allowed if k in keys]
    return result


def default_genres(values):
    # Same selection policy as shared/catalog/genre.js, without translating names.
    return [v for v in values if album_meta.genre_key(v) not in ('music', 'ミュージック')][:1]


def signature(plan):
    payload = json.dumps(plan, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(payload.encode()).hexdigest()


def isrc_diagnostics(rows, overlays, provider_values):
    """Report both independent comparisons with original and saved evidence."""
    details = []
    for row in rows:
        overlay = overlays.get(row['id'], {})
        saved = overlay.get('meta', {}).get('isrc', [])
        saved = track_meta.isrc_value(saved[0]) if len(saved) == 1 else ''
        original = next(iter(track_meta.isrc_tags(row)), '')
        providers = provider_values.get(row['id'], {})
        tag_mismatch = bool(original and saved and original != saved)
        provider_mismatch = len(set(providers.values())) > 1
        if tag_mismatch or provider_mismatch:
            details.append(dict(id=row['id'], title=row['title'], disc=row['disc'], track=row['track'],
                                tagIsrc=original, savedIsrc=saved, savedSource=overlay.get('sources', {}).get('isrc'),
                                providers=providers, tagMismatch=tag_mismatch, providerMismatch=provider_mismatch))
    return details


def plan_album(service, c, aid, fields, profile, *, compare_isrc=True, compare_original=True, include_saved_result=False):
    rows = track_meta.album_rows(c, aid)
    album = metadata_repo.get_meta(c, aid)
    registry = service.metadata.registry
    identifiers = metadata_repo.identifiers_for(c, aid)
    links = {p:ref for p,ref in links_from_identifiers(identifiers, registry).items()
             if not registry.is_supplemental(p)}
    stored_only = {p:record for p,record in identifiers.items() if p not in registry.configs}
    # An unavailable source referenced by the acquisition policy still has a
    # batch error to report. Other unknown records are stored associations only.
    policy_sources = {p for fields in profile.values() for order in fields.values() for p in order}
    unavailable_sources = stored_only.keys() & policy_sources
    effective_album = effective_metadata.album(c, aid, rows, album)['meta']
    protected = service.library.artists.rules.protected
    overlays = metadata_repo.overlays_for(c, rows)
    effective_tracks = {}
    for row in rows:
        overlay = overlays.get(row['id'], {'meta': {}, 'sources': {}})
        tags = effective_metadata.track_tags(row, protected)
        effective_tracks[row['id']] = effective_metadata.resolve(overlay, tags)['meta']
    missing_album = [k for k in fields['album'] if k not in effective_album]
    # Composer and ISRC tag values are suggestions until an overlay is saved.
    missing_tracks = {r['id']: [k for k in fields['track']
                       if k not in (overlays.get(r['id'], {}).get('meta', {})
                                    if k in TAG_RECOMMENDATIONS else effective_tracks[r['id']])]
                      for r in rows}
    # Display saved associations even when the enabled implementation is unavailable.
    status = {entry['id']: 'bound' if links.get(entry['id']) else 'unbound'
              for entry in service.metadata.registry.describe() if entry['enabled']}
    candidates, products = {}, {}
    cache_failures = {p:field_result(FieldStatus.UNAVAILABLE, reason='config_invalid', message='来源配置不可用或未注册') for p in stored_only if p in unavailable_sources}
    status.update({p:'error' for p in cache_failures})
    local = {}
    if links:
        local = service.metadata_context({'albumId': aid, 'field': 'identifiers'}, include_tracks=True)
        for provider, ref in links.items():
            if provider not in status: continue
            try:
                product = ProductFacts(registry.get(provider))
                candidates[provider] = service.metadata.candidate({'provider': provider, 'field': 'identifiers', 'url': ref}, local, cache_only=True, product=product)
                products[provider] = product
                status[provider] = 'cached'
            except ERRORS as exc:
                cache_failures[provider]=failure(exc)
                if cache_failures[provider].reason != 'cache_missing':
                    status[provider] = 'error'
    # Cache existence, independent ISRC diagnosis and permission to use a
    # product for filling are distinct. Never bypass original-tag confirmation.
    provider_values, provider_conflicts, isrc_failures = {}, {}, {}
    for provider, candidate in candidates.items():
        try:
            product = ProductFacts.for_response(registry.get(provider), candidate['raw'], products.get(provider))
            values, conflicts = cached_isrc_comparison(service.metadata, provider, candidate, rows, product=product)
            products[provider] = product
        except Exception as exc:
            # Provider-supplied matching/field handlers may fail during execution,
            # not only during import. Isolate the complete product comparison.
            result = failure(exc)
            isrc_failures[provider] = field_result(result.status, reason=result.reason,
                                                  message=f'ISRC 比较失败：{result.message or type(exc).__name__}')
            continue
        for track_id, value in values.items():
            provider_values.setdefault(track_id, {})[provider] = value
        provider_conflicts[provider] = conflicts
    original_differences, original_errors = [], {}
    for provider, candidate in (candidates.items() if compare_original else ()):
        try:
            capability = metadata_capability(registry.get(provider), 'original_product')
            if capability:
                original_differences.extend(dict(provider=provider, **item) for item in
                                            capability(local, candidate, products.get(provider)))
        except Exception as exc:
            original_errors[provider] = failure(exc).message or type(exc).__name__
    usable = {p: candidate for p, candidate in candidates.items() if p not in isrc_failures}
    fill_failures = {**cache_failures, **isrc_failures}
    writes, skipped = [], []
    actions = {key: action for action, key in TRACK_FIELDS.items()}
    missing_track_keys = {k for keys in missing_tracks.values() for k in keys}
    results = {}
    if usable or TAG_SOURCE in policy_sources:
        for scope, needed in (('album', missing_album), ('track', [actions[k] for k in fields['track'] if k in missing_track_keys])):
            if needed:
                results[scope] = service._batch_metadata({'albumId': aid, 'scope': scope}, cache_only=True,
                    cached_candidates=usable, cached_failures=fill_failures, profile=profile, only_fields=needed, products=products)

    def unavailable(scope, field, action):
        attempts = results.get(scope, {}).get('missingAttempts', {}).get(action)
        if attempts:
            return attempts
        attempts=[]
        for p in profile[scope][field]:
            registry=service.metadata.registry
            if registry.is_supplemental(p): continue
            if p == TAG_SOURCE: state=(FieldStatus.MISSING.value,'field_empty','原始标签暂无此信息')
            elif p in stored_only: state=(FieldStatus.UNAVAILABLE.value,'config_invalid',cache_failures[p].message)
            elif p not in registry.ids(): state=(FieldStatus.UNAVAILABLE.value,'provider_disabled','来源已停用或未注册')
            elif not registry.supports(p,scope,field): state=(FieldStatus.UNSUPPORTED.value,'field_unsupported','该来源不支持此字段')
            elif not links.get(p): state=(FieldStatus.UNAVAILABLE.value,'not_linked','未关联商品')
            elif p not in usable:
                err=fill_failures.get(p) or field_result(FieldStatus.UNAVAILABLE,reason='cache_missing',message='缺少可用缓存')
                state=(err.status.value,err.reason,err.message)
            else: state=(FieldStatus.MISSING.value,'field_empty','该商品暂无此信息')
            attempts.append(dict(provider=p,status=state[0],code=state[1],reason=state[2]))
        return attempts

    def skip(scope, field, attempts, row=None):
        item = dict(scope=scope, field=field, attempts=attempts)
        if row is not None:
            item.update(trackId=row['id'], title=row['title'], disc=row['disc'], track=row['track'])
        skipped.append(item)

    def reason(provider, message, status=FieldStatus.UNAVAILABLE.value, code=None):
        return [dict(provider=provider, reason=message, status=status, code=code)]

    for field in missing_album:
        result = results.get('album', {}).get('results', {}).get(field, {})
        value = result.get('meta', {}).get(field)
        if field == 'genre' and isinstance(value, list):
            value = default_genres(value)
        if value:
            try:
                cleaned, _ = album_meta.validate_meta({field: value}, {field: result['source']})
                if field in cleaned:
                    writes.append(dict(scope='album', field=field, value=cleaned[field], source=result['source']))
                    continue
            except ERRORS:
                skip('album', field, reason(result['source'], '无效字段值'))
                continue
        skip('album', field, unavailable('album', field, field))

    track_results = results.get('track', {}).get('results', {})
    by_field = {key: {r['id']: r for r in track_results.get(action, {}).get('trackCredits', [])}
                for key, action in actions.items()}
    for row in rows:
        for field in missing_tracks[row['id']]:
            action = actions[field]
            result = track_results.get(action, {})
            candidate = by_field[field].get(row['id'])
            if not candidate:
                skip('track', field, unavailable('track', field, action), row)
                continue
            source = candidate.get('source') or result['source']
            status_result=candidate['fieldResult']
            if status_result.status is not FieldStatus.AVAILABLE:
                skip('track',field,reason(source,status_result.message or '获取失败',status_result.status.value,status_result.reason),row)
                continue
            if not candidate.get('matched'):
                skip('track', field, reason(source, '曲目未匹配'), row)
                continue
            value = candidate.get(field, [])
            if field == 'genre':
                value = default_genres(value)
            try:
                value = track_meta.field_values(field, value)
            except ERRORS:
                skip('track', field, reason(source, '无效字段值'), row)
                continue
            if not value:
                skip('track', field, reason(source, '原始标签暂无此信息' if source == TAG_SOURCE else '该商品暂无此信息'), row)
                continue
            writes.append(dict(scope='track', field=field, trackId=row['id'], title=row['title'], disc=row['disc'],
                               track=row['track'], value=value, source=source))
    counts = {s: sum(w['scope'] == s for w in writes) for s in fields}
    # Only confirmed, usable Core candidates contribute to release completeness.
    # Different track counts may represent different editions; leave those unresolved.
    totals = {n for candidate in candidates.values()
              if type(n := candidate.get('tracks')) is int and n > 0}
    remote_count = next(iter(totals)) if len(totals) == 1 else None
    # Retain conflicts only for sources used by the plan; apply filters by selected fields.
    used = {w['source'] for w in writes}
    conflicts = [dict(row, provider=p) for p, entries in provider_conflicts.items() if compare_isrc and p in used
                 for row in entries]
    diagnostics = isrc_diagnostics(rows, overlays, provider_values)
    # The list uses persisted nonempty target values, not raw tags or empty overrides.
    # Keep this progress evidence outside preview/apply and their signatures.
    progress = {'hasSavedResult': (any(album['meta'].get(k) for k in FIELD_KEYS['album']) or
                    any(overlay['meta'].get(k) for overlay in overlays.values() for k in FIELD_KEYS['track']))} if include_saved_result else {}
    first = rows[0]
    return dict(**progress, albumId=aid, title=first['album'], artist=first['albumartist'], library_id=first['library_id'], source=first['source'],
                cover=next((r['cover'] for r in rows if r['cover']), None), tracks=len(rows), links=links, status=status,
                cacheErrors={p: result.message for p, result in cache_failures.items() if status[p] == 'error'},
                **({'storedIdentifiers':stored_only} if stored_only else {}),
                **({'isrcErrors':{p:result.message for p,result in isrc_failures.items()}} if isrc_failures else {}),
                **({'originalProductDifferences':original_differences} if original_differences else {}),
                **({'originalProductErrors':original_errors} if original_errors else {}),
                remoteTrackCount=remote_count, partial=remote_count is not None and len(rows) < remote_count,
                isrcMismatchCount=len(diagnostics), tagIsrcMismatchCount=sum(r['tagMismatch'] for r in diagnostics),
                providerIsrcMismatchCount=sum(r['providerMismatch'] for r in diagnostics), isrcDiagnostics=diagnostics,
                missing={'album':len(missing_album), 'track':sum(map(len, missing_tracks.values()))}, counts=counts,
                skipped=skipped, fields=fields, writes=writes, isrcConflicts=conflicts, registrySignature=service.metadata.registry.signature(), policySignature=signature(profile))


def list_albums(service, params):
    fields = selection({})
    profile = service.policy()
    with service.library.database.connect() as c:
        c.execute('BEGIN')
        ids = repo.indexed_album_ids(c)
        albums = []
        for aid in ids:
            data = plan_album(service, c, aid, fields, profile, compare_isrc=False, include_saved_result=True)
            albums.append({k: v for k, v in data.items() if k not in ('writes', 'fields', 'skipped', 'isrcConflicts', 'isrcDiagnostics')})
    # Only policy-referenced unavailable sources need batch columns. Other
    # stored records remain accessible via the album's association entry.
    stored_providers = sorted({p for album in albums for p in album.get('storedIdentifiers', {}) if p in album['status']})
    details = service.metadata.registry.describe()
    details.extend(dict(id=p, label=p, enabled=False, storedOnly=True) for p in stored_providers)
    for album in albums:
        for p in stored_providers:
            album['status'].setdefault(p, 'unbound')
    return {'albums': albums, 'libraries': [{'id': r['id'], 'name': r.get('name') or r.get('path')} for r in service.library.settings.enabled_libraries()],
            'profile': profile, 'providerDetails':details}


def preview(service, params):
    aid = params.get('albumId')
    if not isinstance(aid, str) or not aid:
        raise ValueError('请选择专辑')
    fields = selection(params)
    profile = service.policy()
    with service.library.database.connect() as c:
        c.execute('BEGIN')
        plan = plan_album(service, c, aid, fields, profile)
    return dict(plan, signature=signature({k:v for k,v in plan.items() if k not in ('originalProductDifferences', 'originalProductErrors')}))


def apply(service, params):
    aid = params.get('albumId')
    if not isinstance(aid, str) or not aid or not isinstance(params.get('signature'), str):
        raise ValueError('请先预览补全')
    fields = selection(params)
    selected = selection({'fields': params.get('applyFields', fields)})
    if any(set(selected[s]) - set(fields[s]) for s in fields):
        raise ValueError('写入范围超出预览')
    # BEGIN IMMEDIATE prevents another writer from changing metadata, bindings or
    # cache snapshots between the verification and commit. Catalog reads never write.
    with service.library.lock, service.lock, service.library.database.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        profile = service.policy()
        plan = plan_album(service, c, aid, fields, profile, compare_original=False)
        if signature(plan) != params['signature']:
            raise ValueError('专辑数据或补全结果已变化，请重新预览')
        used = {w['source'] for w in plan['writes'] if w['field'] in selected[w['scope']]}
        if any(row['provider'] in used for row in plan['isrcConflicts']) and params.get('confirmIsrc') is not True:
            raise ValueError('ISRC 不一致，请确认后写入')
        album = metadata_repo.get_meta(c, aid)
        changes = {}
        counts = {s: 0 for s in fields}
        for w in plan['writes']:
            if w['field'] not in selected[w['scope']]:
                continue
            counts[w['scope']] += 1
            if w['scope'] == 'album':
                overlay = album
            else:
                tid = w['trackId']
                if tid not in changes:
                    changes[tid] = metadata_repo.saved(c, tid)
                overlay = changes[tid]
            overlay['meta'][w['field']] = w['value']
            overlay['sources'][w['field']] = w['source']
        if counts['album']:
            album_meta.put(c, aid, album['meta'], album['sources'], metadata_repo.identifiers_for(c, aid))
        if changes:
            track_meta.save_changes(c, aid, [dict(id=tid, **overlay) for tid, overlay in changes.items()], service.library.artists.rules.protected)
    return {'albumId': aid, 'counts': counts}
