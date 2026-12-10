"""Extract per-song metadata and match tracks within the selected release."""
import json
from collections import Counter
from ...track_meta import name_key, isrc_value, isrc_tags

from .registry import preset_registry
from .handlers import resolve_handler
from .mapping import decode, track_roots, track_attrs, resolve, extract
from .results import field_result

TRACK_FIELDS = {'composer': 'composer', 'lyricist': 'lyricist', 'arranger': 'arranger', 'producer': 'producer', 'track_release_date': 'release_date', 'track_genre': 'genre', 'track_copyright': 'copyright', 'isrc': 'isrc'}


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
        status=extract(cfg,'track',field,track_attrs(cfg,t),protected,resource_obj=extra)
        yield dict(id=tid,title=get('title'),disc=disc,track=number,isrc=text(isrc_value(get('isrc')) or get('isrc')),
                   duration=dur,values=status['value'] or [],fieldResult=status)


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
        if len(candidates)==1 and compatible(l,remote[candidates[0]]):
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
        status=(field_result('unsupported',reason='field_unsupported',message='平台不提供此字段') if cfg['mapping']['track'][field] is None else r['fieldResult'] if r else field_result('unavailable',reason='track_unmatched',message='曲目未匹配'))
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
    values = row['fieldResult']['value'] if row and row['fieldResult']['status'] == 'available' else None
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
