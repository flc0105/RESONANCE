"""Extract per-song metadata and match tracks within the selected release."""
import json
from collections import Counter
from ...track_meta import name_key, isrc_value, isrc_tags

from .registry import preset_registry
from .handlers import resolve_handler
from .mapping import decode, track_roots, track_attrs, resolve, extract
from .results import field_result, FieldStatus
from .contracts import ProductMatch

from ...metadata_contract import TRACK_ACTIONS

TRACK_FIELDS = {action: key for key, action in TRACK_ACTIONS.items()}


def text(value):
    return name_key(value) if isinstance(value, str) else ''


def positive(value):
    try:
        n = int(value)
        return n if n > 0 else 0
    except (TypeError, ValueError, OverflowError):
        return 0


def remote_rows(cfg, result, protected, field, resource=None):
    data=decode(cfg,result['raw'])
    spec=cfg['matching']['remoteTrack']
    joined={}
    if resource is not None:
        for t in track_roots(cfg,resource):
            tid=str(resolve(spec['id'],t) or '')
            if not tid or tid in joined: raise ValueError('附加资源曲目身份异常')
            joined[tid]=track_attrs(cfg,t)
    for t in track_roots(cfg,data):
        if not isinstance(t,dict): continue
        def get(key): return resolve(spec[key],t) if key in spec else None
        tid=str(get('id') or '')
        if 'positionHandler' in spec: disc,number=resolve_handler(spec['positionHandler'])(t)
        else: disc,number=positive(get('disc')),positive(get('track'))
        dur=positive(get('duration'))/(1000 if spec.get('durationUnit')=='milliseconds' else 1)
        extra=joined.get(tid)
        status=(extract(cfg,'track',field,track_attrs(cfg,t),protected,resource_obj=extra)
                if field is not None else field_result(FieldStatus.UNSUPPORTED))
        yield dict(id=tid,title=get('title'),disc=disc,track=number,isrc=text(isrc_value(get('isrc')) or get('isrc')),
                   duration=dur,values=status.value or [],fieldResult=status)


def local_row(row, cfg, catalogs):
    tags = {}
    for key, value in json.loads(row['tags'] or '[]'):
        tags.setdefault(key.casefold(), []).append(value)
    def unique(key):
        values = set(tags.get(key, [])) - {''}
        return next(iter(values)) if len(values) == 1 else ''
    spec=cfg['matching']; pid=''
    if 'localIdentityHandler' in spec:
        pid=resolve_handler(spec['localIdentityHandler'])(unique,tags,row,catalogs)
    elif 'localProductTag' in spec and unique(spec['localProductTag']) in catalogs and (not spec.get('localSources') or text(row['source']) in spec['localSources']):
        pid=unique(spec['localTrackTag'])
    return dict(id=row['id'], provider_id=pid, title=row['title'], disc=row['disc'] or 1, track=row['track'],
                duration=row['duration'], isrc=text(next(iter(isrc_tags(row)), '') or unique('isrc') or unique('tsrc')))


def disc_positions(rows):
    """Map complete disc-local or release-wide numbering to disc-local positions."""
    discs = sorted({r['disc'] for r in rows})
    if not discs or discs != list(range(1, len(discs)+1)):
        return {}
    positions = {}
    offset = 0
    for disc in discs:
        numbers = sorted(r['track'] or 0 for r in rows if r['disc'] == disc)
        within = list(range(1, len(numbers)+1))
        if numbers != within and numbers != [offset+n for n in within]:
            return {}
        positions.update({(disc, n): (disc, i) for n, i in zip(numbers, within)})
        offset += len(numbers)
    return positions


def matched_rows(cfg, result, rows, remote, *, use_isrc=True):
    local = [local_row(r, cfg, result['catalogs']) for r in rows]
    # mora omits disc numbers on single-disc releases. Keep unknown discs
    # unmatched by position when either release indicates multiple discs.
    if cfg['matching'].get('allowMissingDisc') and {l['disc'] for l in local} == {1} and all(r['disc'] in (0, 1) for r in remote):
        for r in remote:
            r['disc'] = r['disc'] or 1
    local_positions = disc_positions(local)
    remote_positions = disc_positions(remote)

    def same_position(l, r):
        lp, rp = (l['disc'], l['track']), (r['disc'], r['track'])
        # Normalize both sides only when both numbering schemes are complete.
        if local_positions and remote_positions:
            lp, rp = local_positions[lp], remote_positions[rp]
        return bool(l['track'] and lp == rp)

    def compatible(l, r):
        return not (l['duration'] and r['duration'] and abs(l['duration']-r['duration']) > 3)

    def duration_matches(l, r):
        return bool(l['duration'] and r['duration'] and compatible(l, r))

    def identity_conflict(l, r):
        return bool(use_isrc and l['isrc'] and r['isrc'] and l['isrc'] != r['isrc'])

    def same_title(l, r):
        return bool(text(l['title']) and text(l['title']) == text(r['title']))

    # Never match by response array index. Each remote row may be used once.
    pending = {}
    multi_disc = len({l['disc'] for l in local}) > 1
    # mora can number all discs consecutively (trackNo 1..N). Translate
    # local disc/track positions only when both numbering schemes are complete.
    # The remote list order is not evidence of a match.
    global_positions = {}
    if (cfg['matching'].get('allowReleaseWideNumbers') and multi_disc and len(remote) >= len(local) and all(not r['disc'] for r in remote)
            and sorted(r['track'] for r in remote) == list(range(1, len(remote)+1))):
        if local_positions:
            ordered = sorted(local, key=lambda l: local_positions[l['disc'], l['track']])
            global_positions = {l['id']: i for i, l in enumerate(ordered, 1)}
    def exact_audio(l, r):
        return duration_matches(l, r) and same_title(l, r) and not identity_conflict(l, r)

    def unique_audio(l, r):
        return (exact_audio(l, r)
                and sum(exact_audio(l, other) for other in remote) == 1
                and sum(exact_audio(other, r) for other in local) == 1)

    for l in local:
        candidates = [i for i,r in enumerate(remote) if l['provider_id'] and l['provider_id']==r['id']]
        if not candidates and use_isrc:
            candidates = [i for i,r in enumerate(remote) if l['isrc'] and l['isrc']==r['isrc']]
        if not candidates:
            positions = [i for i,r in enumerate(remote) if same_position(l,r) or
                         (global_positions and r['track']==global_positions.get(l['id']))]
            # A manually selected release with matching position and duration
            # is sufficient, regardless of title spelling or annotations.
            if len(positions) > 1:
                continue
            # If an edition has extra songs, a unique exact title and duration
            # can identify a shifted position before the positional match.
            alternate = [i for i,r in enumerate(remote)
                         if ((cfg['matching'].get('allowMissingDisc') and multi_disc and not r['disc']) or
                             (cfg['matching'].get('allowShiftedEdition') and len(local) != len(remote)))
                         and unique_audio(l,r)]
            if len(alternate)==1:
                candidates=alternate
            else:
                candidates=[i for i in positions if compatible(l,remote[i]) and
                            (duration_matches(l,remote[i]) or (same_title(l,remote[i]) and not identity_conflict(l,remote[i])))]
        # Native IDs and unique ISRCs identify recordings independently of duration.
        # Positional and title fallbacks above already check duration compatibility.
        if len(candidates)==1:
            pending[l['id']]=candidates[0]
    counts = Counter(pending.values())
    return [(l, remote[i] if (i := pending.get(l['id'])) is not None and counts[i] == 1 else None)
            for l in local]


def match(provider, result, rows, protected=(), field='composer', registry=None, resource=None):
    cfg=(registry or preset_registry()).get(provider)
    if field not in cfg['mapping']['track']:
        raise ValueError('无效曲目元数据来源')
    remote = list(remote_rows(cfg, result, protected, field, resource))
    out = []
    for l, r in matched_rows(cfg, result, rows, remote):
        status=(field_result(FieldStatus.UNSUPPORTED,reason='field_unsupported',message='平台不提供此字段') if cfg['mapping']['track'][field] is None else r['fieldResult'] if r else field_result(FieldStatus.UNAVAILABLE,reason='track_unmatched',message='曲目未匹配'))
        out.append(dict(id=l['id'], title=l['title'], disc=l['disc'], track=l['track'], matched=r is not None, fieldResult=status, **{field: r['values'] if r else []}))
    return out


def product_isrc_rows(metadata, provider, result):
    """Extract ISRC via the standard mapping, including already cached resources."""
    cfg = metadata.registry.get(provider)
    rule = cfg['mapping']['track']['isrc']
    if rule is None:
        return []
    if isinstance(rule, dict) and 'resource' in rule:
        try:
            resource, _ = metadata.resource(provider, rule['resource'], result['url'], cache_only=True)
            return list(remote_rows(cfg, result, (), 'isrc', resource))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
            # An unavailable optional resource must not block the product preview.
            pass
    return list(remote_rows(cfg, result, (), 'isrc'))


def mapped_isrc(row):
    values = row['fieldResult'].value if row and row['fieldResult'].status is FieldStatus.AVAILABLE else None
    return isrc_value(values[0]) if isinstance(values, list) and len(values) == 1 else ''


def isrc_preview(metadata, provider, result, rows):
    """Compare original tags only for one-to-one matched tracks."""
    remote = product_isrc_rows(metadata, provider, result)
    if not remote:
        return {}
    tracks = [dict(title=r['title'], isrc=mapped_isrc(r)) for r in remote]
    tags = {r['id']: next(iter(isrc_tags(r)), '') for r in rows}
    conflicts = []
    for l, r in matched_rows(metadata.registry.get(provider), result, rows, remote):
        original, online = tags[l['id']], mapped_isrc(r)
        if original and online and original != online:
            conflicts.append(dict(id=l['id'], title=l['title'], disc=l['disc'], track=l['track'],
                                  tagIsrc=original, remoteIsrc=online))
    return dict(productTracks=tracks, isrcConflicts=conflicts)


def cached_isrc_values(metadata, candidates, rows):
    """Compare matched recordings independently of the ISRC being audited."""
    values = {}
    for provider, result in candidates.items():
        remote = product_isrc_rows(metadata, provider, result)
        if not remote:
            continue
        for local, matched in matched_rows(metadata.registry.get(provider), result, rows, remote, use_isrc=False):
            if value := mapped_isrc(matched):
                values.setdefault(local['id'], {})[provider] = value
    return values


def first_track_isrc(rows, position, value):
    """Disc 1 / Track 1 only; neither response order nor partial local order is identity."""
    first = [r for r in rows if isinstance(r, dict) and position(r) == (1, 1)]
    return isrc_value(value(first[0])) if len(first) == 1 else ''


def product_upc(value):
    # Preserve the provider's representation, including leading zeros.
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        value = str(value).strip()
        if value.isascii() and value.isdigit():
            return value
    return None


def normalized_gtin(value):
    code = product_upc(value)
    if not code or len(code) not in (8, 12, 13, 14):
        return None
    if sum(int(n) * (1 if i % 2 == 0 else 3) for i, n in enumerate(reversed(code))) % 10:
        return None
    return code.zfill(14)


def product_match(cfg, result, local, *, audio_spec=None, title_key=text):
    """Complete-product evidence. Native identity is stronger than recording identity.

    ISRCs come from original tags, not editable overlays or remote fallback values.
    Do not use the weaker positional fallback of the metadata extraction matcher
    as evidence of a release identity. A guess needs a complete release layout.
    """
    rows = (local or {}).get('trackRows') or []
    if not rows or not result.get('raw') or not result.get('catalogs'):
        return None
    try:
        remote = list(remote_rows(cfg, result, (), 'isrc'))
        originals = [local_row(row, cfg, result['catalogs']) for row in rows]
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        # Optional match evidence must not invalidate a usable product preview.
        return None
    if not remote or len(remote) != result.get('tracks'):
        return None
    local_by_id = {r['id']: row for r, row in zip(originals, rows)}
    local_isrc = {r['id']: next(iter(isrc_tags(row)), '') for r, row in zip(originals, rows)}
    ids = Counter(r['id'] for r in remote)
    if len(local_by_id) != len(rows):
        return None
    remote_audio = {}
    if audio_spec:
        spec = cfg['matching']['remoteTrack']['id']
        for r in track_roots(cfg, decode(cfg, result['raw'])):
            remote_audio[str(resolve(spec, r) or '')] = audio_spec(r)

    def compatible(l, r, *, guess=False):
        a, b = l['duration'], r['duration']
        if a and b and abs(a-b) > 3:
            return False
        original, online = local_isrc[l['id']], mapped_isrc(r)
        if original and online and original != online:
            return False
        if audio_spec:
            raw = local_by_id[l['id']]
            spec = remote_audio.get(r['id'], {})
            for key in ('bits', 'rate', 'channels'):
                a, b = positive(raw.get(key)), positive(spec.get(key))
                if a and b and a != b:
                    return False
                # A Qobuz guess must be able to distinguish the lossless edition.
                if guess and key != 'channels' and not (a and b):
                    return False
        return True

    native = {r['id']: r for r in remote if r['id'] and ids[r['id']] == 1}
    native_ids = [l['provider_id'] for l in originals]
    if (all(native_ids) and len(set(native_ids)) == len(rows)
            and all(pid in native and compatible(l, native[pid]) for l, pid in zip(originals, native_ids))):
        return ProductMatch.EXACT.value

    # A contradictory native ID for this same product is not a recording guess.
    if any(native_ids) or len(rows) != len(remote) or any(not tid or count != 1 for tid, count in ids.items()):
        return None
    if not (title_key(local.get('album')) and title_key(local.get('album')) == title_key(result.get('title'))
            and text(local.get('artist')) and text(local.get('artist')) == text(result.get('artist'))):
        return None
    lp, rp = disc_positions(originals), disc_positions(remote)
    if not lp or not rp or set(lp.values()) != set(rp.values()):
        return None
    remote_by_position = {rp[(r['disc'], r['track'])]: r for r in remote}
    matches = 0
    for l in originals:
        r = remote_by_position[lp[(l['disc'], l['track'])]]
        if not compatible(l, r, guess=True):
            return None
        if local_isrc[l['id']] and local_isrc[l['id']] == mapped_isrc(r):
            matches += 1
        elif not (text(l['title']) and text(l['title']) == text(r['title']) and l['duration'] and r['duration']):
            return None
    return ProductMatch.BEST_GUESS.value if matches else None


def search_product_match(cfg, result, local, *, complete=False, cached=None, audio_spec=None, title_key=text):
    """Use summary evidence only when complete track evidence is unavailable.

    Cached details are evidence for the same product, not a source of new search
    display fields. A known conflict never falls back to a weaker guess.
    """
    rows = (local or {}).get('trackRows') or []
    if not cfg or not rows:
        return None
    if complete:
        return product_match(cfg, result, local, audio_spec=audio_spec, title_key=title_key)
    try:
        originals = [local_row(row, cfg, result['catalogs']) for row in rows]
        positions = disc_positions(originals)
        if len({r['id'] for r in originals}) != len(rows):
            return None
        # A complete cached product must pass the same strict check as a preview.
        # A negative result is not permission to fall back to title-only evidence.
        cached_match = product_match(cfg, cached, local, audio_spec=audio_spec, title_key=title_key) if cached else None
        if cached and not cached_match:
            return None
        if cached_match != ProductMatch.EXACT.value:
            if not positions or positive(result.get('tracks')) != len(rows):
                return None
            if not (title_key(local.get('album')) and title_key(local.get('album')) == title_key(result.get('title'))
                    and text(local.get('artist')) and text(local.get('artist')) == text(result.get('artist'))):
                return None
            if audio_spec:
                # The album summary describes maxima, not every track's format.
                # Compare like with like, including releases with mixed rates.
                for key in ('bits', 'rate', 'channels'):
                    values = [positive(row.get(key)) for row in rows]
                    remote_max = positive(result.get(key))
                    if not cached_match and key != 'channels' and not (all(values) and remote_max):
                        return None
                    if all(values) and remote_max and max(values) != remote_max:
                        return None
        if result.get('raw'):
            remote = list(remote_rows(cfg, result, (), 'isrc'))
            local_by_pos = {(r['disc'], r['track']): (r, row) for r, row in zip(originals, rows)}
            local_by_native = {r['provider_id']: (r, row) for r, row in zip(originals, rows) if r['provider_id']}
            # A partial response cannot establish release-wide numbering; only
            # compare explicit positions or original native track identifiers.
            remote_audio = {}
            if audio_spec:
                spec = cfg['matching']['remoteTrack']['id']
                remote_audio = {str(resolve(spec, r) or ''): audio_spec(r) for r in track_roots(cfg, decode(cfg, result['raw']))}
            seen = set()
            for r in remote:
                pos = (r['disc'], r['track'])
                if not all(pos):
                    if mapped_isrc(r):
                        return None
                    continue
                if pos in seen:
                    return None
                seen.add(pos)
                pair = local_by_native.get(r['id']) or local_by_pos.get(pos)
                if not pair:
                    if cached_match == ProductMatch.EXACT.value:
                        continue  # locally purchased subset
                    return None
                l, row = pair
                if l['provider_id'] and r['id'] and l['provider_id'] != r['id']:
                    return None
                original, online = next(iter(isrc_tags(row)), ''), mapped_isrc(r)
                if original and online and original != online:
                    return None
                if l['duration'] and r['duration'] and abs(l['duration'] - r['duration']) > 3:
                    return None
                if (cached_match != ProductMatch.EXACT.value and not (original and original == online)
                        and text(l['title']) and text(r['title']) and text(l['title']) != text(r['title'])):
                    return None
                for key, value in remote_audio.get(r['id'], {}).items():
                    if key in ('bits', 'rate', 'channels') and positive(row.get(key)) and positive(value) and positive(row.get(key)) != positive(value):
                        return None
        return cached_match or ProductMatch.BEST_GUESS.value
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        return None


def unique_product_matches(hits, local=None):
    """Label at most one candidate; a unanimous original UPC can break a guess tie."""
    exact = [r for r in hits if r.get('match') == ProductMatch.EXACT.value]
    eligible = exact or [r for r in hits if r.get('match') == ProductMatch.BEST_GUESS.value]
    if not exact and len(eligible) > 1:
        # A different UPC is not a recording conflict across platforms. Only a
        # positive, unambiguous original-tag match may distinguish tied guesses.
        try:
            tags = [{normalized_gtin(v) for k, v in json.loads(row['tags'] or '[]') if k.casefold() == 'upc'}
                    for row in (local or {}).get('trackRows', [])]
            if tags and len(tags[0]) == 1 and None not in tags[0] and all(t == tags[0] for t in tags):
                matching = [r for r in eligible if normalized_gtin(r.get('upc')) in tags[0]]
                if len(matching) == 1:
                    eligible = matching
        except (ValueError, TypeError, KeyError, AttributeError):
            pass
    chosen = eligible[0] if len(eligible) == 1 else None
    for r in hits:
        if r is not chosen:
            r.pop('match', None)
    return hits
