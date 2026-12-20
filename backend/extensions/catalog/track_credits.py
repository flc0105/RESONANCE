"""Extract per-song metadata and match tracks within the selected release."""
from collections import Counter
from backend.metadata.track import isrc_tags, isrc_value, empty_field_value

from .registry import preset_registry
from .mapping import track_roots, track_attrs
from .product_facts import (ProductFacts, TrackMapping, local_row, disc_positions,
                            field_isrc, same_name, duration_compatible)
from .results import field_result, FieldStatus

from backend.metadata.contract import TRACK_ACTIONS

TRACK_FIELDS = {action: key for key, action in TRACK_ACTIONS.items()}


def mapped_rows(product, protected, field, resource=None):
    cfg = product.cfg
    mapping=TrackMapping(cfg['matching']['remoteTrack'])
    joined={}
    if resource is not None:
        for t in track_roots(cfg,resource):
            tid=mapping.identity(t)
            if not tid or tid in joined: raise ValueError('附加资源曲目身份异常')
            joined[tid]=track_attrs(cfg,t)
    for t, facts in product.tracks():
        extra=joined.get(facts['id'])
        status=(product.field(t,field,protected,resource_obj=extra)
                if field is not None else field_result(FieldStatus.UNSUPPORTED))
        yield dict(facts,values=status.value if status.value is not None else empty_field_value(field),fieldResult=status)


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
        return duration_compatible(l['duration'], r['duration'])

    def duration_matches(l, r):
        return bool(l['duration'] and r['duration'] and compatible(l, r))

    def identity_conflict(l, r):
        return bool(use_isrc and l['isrc'] and r['isrc'] and l['isrc'] != r['isrc'])

    def same_title(l, r):
        return same_name(l['title'], r['title'])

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


def match(provider, result, rows, protected=(), field='composer', registry=None, resource=None, *, product=None):
    cfg=(registry or preset_registry()).get(provider)
    if field not in cfg['mapping']['track']:
        raise ValueError('无效曲目元数据来源')
    product = ProductFacts.for_response(cfg, result['raw'], product)
    remote = list(mapped_rows(product, protected, field, resource))
    out = []
    for l, r in matched_rows(cfg, result, rows, remote):
        status=(field_result(FieldStatus.UNSUPPORTED,reason='field_unsupported',message='该来源不支持此字段') if cfg['mapping']['track'][field] is None else r['fieldResult'] if r else field_result(FieldStatus.UNAVAILABLE,reason='track_unmatched',message='曲目未匹配'))
        out.append(dict(id=l['id'], title=l['title'], disc=l['disc'], track=l['track'], matched=r is not None, fieldResult=status, **{field: r['values'] if r else empty_field_value(field)}))
    return out


def product_isrc_rows(metadata, provider, result, *, product=None):
    """Extract ISRC via the standard mapping, including already cached resources."""
    cfg = metadata.registry.get(provider)
    rule = cfg['mapping']['track'].get('isrc')
    if rule is None:
        return []
    product = ProductFacts.for_response(cfg, result['raw'], product)
    if isinstance(rule, dict) and 'resource' in rule:
        try:
            resource, _ = metadata.resource(provider, rule['resource'], result['url'], cache_only=True)
            return list(mapped_rows(product, (), 'isrc', resource))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
            # An unavailable optional resource must not block the product preview.
            pass
    return list(mapped_rows(product, (), 'isrc'))


def mapped_isrc(row):
    return field_isrc(row['fieldResult']) if row else ''


def isrc_preview(metadata, provider, result, rows, *, remote=None, product=None):
    """Compare original tags only for one-to-one matched tracks."""
    if remote is None:
        remote = product_isrc_rows(metadata, provider, result, product=product)
    if not remote:
        return {}
    return _preview(metadata.registry.get(provider), result, rows, remote, mapped_isrc)


def product_preview_evidence(product, result, rows):
    # Release consumers have no editable field or resource to project.
    remote = [dict(facts) for _, facts in product.tracks()]
    return _preview(product.cfg, result, rows, remote,
                    lambda row: isrc_value(row['isrc']) if row else '') if remote else {}


def _preview(cfg, result, rows, remote, recording):
    tracks = [dict(title=r['title'], isrc=recording(r)) for r in remote]
    tags = {r['id']: next(iter(isrc_tags(r)), '') for r in rows}
    conflicts = []
    for l, r in matched_rows(cfg, result, rows, remote):
        original, online = tags[l['id']], recording(r)
        if original and online and original != online:
            conflicts.append(dict(id=l['id'], title=l['title'], disc=l['disc'], track=l['track'],
                                  tagIsrc=original, remoteIsrc=online))
    return dict(productTracks=tracks, isrcConflicts=conflicts)


def cached_isrc_comparison(metadata, provider, result, rows, *, product=None):
    """Compare a single cached product for diagnostics and write confirmation."""
    remote = product_isrc_rows(metadata, provider, result, product=product)
    if not remote:
        return {}, []
    # Matching can normalize disc positions in-place; keep the two comparisons independent.
    conflicts = isrc_preview(metadata, provider, result, rows,
                             remote=[dict(r) for r in remote]).get('isrcConflicts', [])
    values = {}
    for local, matched in matched_rows(metadata.registry.get(provider), result, rows, remote, use_isrc=False):
        if value := mapped_isrc(matched):
            values[local['id']] = value
    return values, conflicts
