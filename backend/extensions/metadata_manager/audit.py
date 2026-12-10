"""Read-only audit of confirmed catalog snapshots, independent of fill policy."""
import json
from collections import Counter
from ...track_meta import album_rows, isrc_tags
from ..catalog import mora, qobuz
from ..catalog.identifiers import links_for
from ..catalog.mapping import decode, track_roots, track_attrs
from ..catalog.track_credits import (remote_rows, product_isrc_rows, matched_rows, mapped_isrc,
                                     positive, normalized_gtin)
from ..catalog.metadata import ERRORS

AUDIO = {'mora': mora.audio_spec, 'qobuz': qobuz.audio_spec,
         'ototoy': lambda t: {'bits': t.get('bit_depth'), 'rate': t.get('freq')}}
UPC_PROVIDERS = {'apple', 'qobuz'}
FIELDS = ('codec', 'bits', 'rate', 'channels')


def compare(values, expected, normalize=lambda v: v):
    """Missing or invalid evidence is not agreement. Keep original values for display."""
    valid = {k: n for k, v in values.items() if (n := normalize(v)) is not None and n != ''}
    missing = [p for p in expected if p not in valid]
    state = ('different' if len(set(valid.values())) > 1 else 'insufficient' if len(valid) < 2
             else 'partial' if missing else 'same')
    return dict(status=state, values=values, missing=missing)


def dimension(items):
    counts = Counter(i['status'] for i in items)
    status = ('different' if counts['different'] else 'na' if not items or counts['na'] == len(items)
              else 'same' if counts['same'] + counts['na'] == len(items)
              else 'partial' if counts['same'] or counts['partial'] else 'insufficient')
    return dict(status=status, counts=dict(counts), items=items)


def audio_values(spec):
    if not spec:
        return {}
    codec = str(spec.get('codec') or '').strip().upper()
    return {k: v for k, v in {'codec': codec, **{k: positive(spec.get(k)) for k in FIELDS[1:]}}.items() if v}


def audio_item(row, matched, providers):
    local = audio_values(dict(row))
    specs = {p: audio_values(matched[p].get('audio')) if p in matched else {} for p in providers}
    differences, missing, compared = [], [], 0
    for p, spec in specs.items():
        common = set(local) & set(spec)
        if common:
            compared += 1
        for key in FIELDS:
            if key not in common: continue
            # A generic local AAC codec does not establish its exact profile.
            if key == 'codec' and {local[key], spec[key]} == {'AAC', 'AAC-LC'}: continue
            if local[key] != spec[key]: differences.append(dict(provider=p, field=key))
        # A known sampling rate is the minimum; lossless depth is compared if available.
        required = {'rate'}
        if p in ('mora', 'qobuz'):
            required.add('codec')
        if spec.get('codec') == 'FLAC' or p == 'ototoy':
            required.add('bits')
        if not required <= common:
            missing.append(p)
    return dict(status='different' if differences else 'na' if not providers else
                'insufficient' if not compared else 'partial' if missing else 'same',
                values={'local': local, **specs}, missing=missing, differences=differences)


def evidence(metadata, provider, candidate, rows):
    cfg = metadata.registry.get(provider)
    data = decode(cfg, candidate['raw'])
    raw = [t for t in track_roots(cfg, data) if isinstance(t, dict)]
    rule = cfg['mapping']['track'].get('isrc')
    remote = product_isrc_rows(metadata, provider, candidate) if rule is not None else list(remote_rows(cfg, candidate, (), None))
    if len(remote) != len(raw):
        raise ValueError('曲目证据不完整')
    if provider == 'ototoy':
        # Only the existing single-disc inference, scoped to audit. Never infer a multi-disc layout.
        cfg = {**cfg, 'matching': {**cfg['matching'], 'allowMissingDisc': True}}
    spec = AUDIO.get(provider)
    for r, t in zip(remote, raw):
        r['audio'] = spec(track_attrs(cfg, t)) if spec else {}
    pairs = matched_rows(cfg, candidate, rows, remote, use_isrc=False)
    matched = {l['id']: r for l, r in pairs if r is not None}
    return dict(matched=matched, total=candidate.get('tracks'), upc=candidate.get('upc'),
                date=candidate.get('meta', {}).get('release_date'), isrc=rule is not None,
                has_date=cfg['mapping']['album'].get('release_date') is not None)


def summarize(rows, products):
    """All available linked snapshots; never use saved overlays as original evidence."""
    audio_providers = [p for p in products if p in AUDIO]
    isrc_providers = [p for p, v in products.items() if v['isrc']]
    audios, isrcs = [], []
    for row in rows:
        identity = {k: row[k] for k in ('id', 'title', 'disc', 'track')}
        matched = {p: v['matched'][row['id']] for p, v in products.items() if row['id'] in v['matched']}
        audios.append({**identity, **audio_item(row, matched, audio_providers)})
        values = {'local': next(iter(isrc_tags(row)), '') or None,
                  **{p: mapped_isrc(matched.get(p)) or None for p in isrc_providers}}
        item = compare(values, isrc_providers)
        if not isrc_providers: item['status'] = 'na' if products else 'insufficient'
        isrcs.append({**identity, **item})
    if not products:
        for item in audios: item['status'] = 'insufficient'
    # UPC is release evidence; use original tag values only, preserve spelling and leading zeros.
    local_upcs = sorted({str(v).strip() for r in rows for k, v in json.loads(r['tags'] or '[]')
                        if k.casefold() == 'upc' and str(v).strip()})
    local_valid = {normalized_gtin(v) for v in local_upcs} - {None}
    upc_providers = [p for p,v in products.items() if p in UPC_PROVIDERS or v['upc']]
    upcs = {p: products[p]['upc'] for p in upc_providers}
    upcs['local'] = None
    if len(local_valid) == 1:
        upcs['local'] = next(v for v in local_upcs if normalized_gtin(v))
    upc = compare(upcs, upc_providers, normalized_gtin)
    if local_upcs: upc['values']['local'] = ' / '.join(local_upcs)
    if len(local_valid) > 1: upc['status'] = 'different'
    elif local_upcs and any(not normalized_gtin(v) for v in local_upcs) and upc['status'] == 'same': upc['status'] = 'partial'
    if not upc_providers and upc['status'] != 'different': upc['status'] = 'na' if products else 'insufficient'
    dates = {p: v['date'] for p, v in products.items() if v['has_date']}
    date = compare(dates, dates)
    if not dates and products: date['status'] = 'na'
    local_count = len(rows)
    counts = {}
    for p, v in products.items():
        total, matched = positive(v['total']) or None, len(v['matched'])
        kind = ('unknown' if total is None else 'unmatched' if matched < min(total, local_count)
                else 'partial' if local_count < total else 'extra' if local_count > total else 'complete')
        counts[p] = dict(total=total, matched=matched, kind=kind)
    count = compare({'local': local_count, **{p: v['total'] for p,v in counts.items()}}, counts)
    if count['status'] == 'same' and any(v['matched'] != local_count for v in counts.values()): count['status'] = 'partial'
    count['correspondence'] = counts
    count['editionDifference'] = len({v['total'] for v in counts.values() if v['total'] is not None}) > 1
    return dict(audio=dimension(audios), upc=dimension([upc]), isrc=dimension(isrcs),
                tracks=dimension([count]), date=dimension([date]))


def audit_album(service, params):
    aid = params.get('albumId')
    if not isinstance(aid, str) or not aid:
        raise ValueError('请选择专辑')
    registry = service.metadata.registry
    with service.library.db() as c:
        c.execute('BEGIN')
        rows = album_rows(c, aid)
        links = links_for(c, aid, registry)
        local = dict(album=rows[0]['album'], artist=rows[0]['albumartist'], trackRows=[dict(r) for r in rows])
        products, sources = {}, {}
        for p, ref in links.items():
            sources[p] = dict(label=registry.get(p).get('label', p), ref=ref, status='missing')
            if p not in registry.ids(role=None):
                sources[p]['status'] = 'disabled'
                continue
            try:
                # Supplemental providers expose a manual field, not the identifiers action.
                field = next((k for k,v in registry.get(p)['mapping']['album'].items() if v is not None), None) if registry.is_supplemental(p) else 'identifiers'
                if not field: continue
                candidate = service.metadata.candidate(dict(provider=p, field=field, url=ref), local, cache_only=True)
                # Check evidence separately so a damaged product cannot hide other providers.
                products[p] = evidence(service.metadata, p, candidate, rows)
                sources[p]['status'] = 'cached'
            except ERRORS as exc:
                sources[p]['reason'] = str(exc)
        dimensions = summarize(rows, products)
        return dict(albumId=aid, title=rows[0]['album'], artist=rows[0]['albumartist'], tracks=len(rows),
                    sources=sources, dimensions=dimensions)
