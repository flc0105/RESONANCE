"""Extract per-song metadata and match tracks within the selected release."""
import json
from collections import Counter
from ...track_meta import split_credit_names, name_key, isrc_value, isrc_tags
from ...album_meta import release_date

from ...sources import MORA_TRACK, MORA_PRODUCT
from ..qobuz.tagging import tracks, display_title, track_pos, name
from . import mora
from .identifiers import CATALOG_PROVIDERS

TRACK_VALUE_PROVIDERS = {'composer': ('apple', 'mora', 'qobuz'), 'lyricist': ('mora',), 'arranger': ('mora',), 'producer': ('mora',), 'release_date': ('apple',), 'genre': ('apple',), 'copyright': ('mora', 'qobuz'), 'isrc': ('apple', 'qobuz')}
TRACK_FIELDS = {'composer': 'composer', 'lyricist': 'lyricist', 'arranger': 'arranger', 'producer': 'producer', 'track_release_date': 'release_date', 'track_genre': 'genre', 'track_copyright': 'copyright', 'isrc': 'isrc'}


def text(value):
    return name_key(value) if isinstance(value, str) else ''


def positive(value):
    try:
        n = int(value)
        return n if n > 0 else 0
    except (TypeError, ValueError, OverflowError):
        return 0


def credit_names(value, protected):
    try:
        return split_credit_names(value, protected)
    except ValueError:
        return []


def scalar_values(value):
    return [value.strip()] if isinstance(value, str) and value.strip() else []


def date_values(value):
    try:
        return [release_date(value)]
    except ValueError:
        return []


def remote_rows(provider, result, protected, field, localized_genres):
    raw = result['raw']
    if provider == 'apple':
        for t in json.loads(raw)['data'][0]['relationships']['tracks']['data']:
            a = t.get('attributes', {})
            yield dict(id=str(t.get('id') or ''), title=a.get('name'), disc=positive(a.get('discNumber')), track=positive(a.get('trackNumber')),
                       isrc=text(isrc_value(a.get('isrc')) or a.get('isrc')), duration=positive(a.get('durationInMillis'))/1000, values=(localized_genres.get(str(t.get('id') or ''), []) if field == 'genre' else credit_names(a.get('composerName'), protected) if field == 'composer' else scalar_values(isrc_value(a.get('isrc'))) if field == 'isrc' else date_values(a.get('releaseDate')) if field == 'release_date' else []))
    elif provider == 'qobuz':
        for t in tracks(json.loads(raw)):
            disc, track = track_pos(t)
            yield dict(id=str(t.get('id') or ''), title=display_title(t), disc=disc, track=track, isrc=text(isrc_value(t.get('isrc')) or t.get('isrc')),
                       duration=positive(t.get('duration')), values=credit_names(name(t, 'composer'), protected) if field == 'composer' else scalar_values(t.get('copyright')) if field == 'copyright' else scalar_values(isrc_value(t.get('isrc'))) if field == 'isrc' else [])
    else:
        for t in mora.parse_metadata(raw).get('trackList') or []:
            if not isinstance(t, dict):
                continue
            yield dict(id=str(t.get('musicId') or ''), title=t.get('title') or t.get('musicTitle'),
                       disc=positive(t.get('discNumber') or t.get('discNo')), track=positive(t.get('trackNumber') or t.get('trackNo')),
                       isrc=text(isrc_value(t.get('isrc')) or t.get('isrc')), duration=positive(t.get('duration')), values=credit_names(t.get('lyrics' if field == 'lyricist' else field), protected) if field in ('composer', 'lyricist', 'arranger', 'producer') else scalar_values(t.get('master')) if field == 'copyright' else [])


def local_row(row, provider, catalogs, qobuz_id=None):
    tags = {}
    for key, value in json.loads(row['tags'] or '[]'):
        tags.setdefault(key.casefold(), []).append(value)
    def unique(key):
        values = set(tags.get(key, [])) - {''}
        return next(iter(values)) if len(values) == 1 else ''
    pid = ''
    if provider == 'mora' and unique(MORA_PRODUCT) in catalogs:
        pid = unique(MORA_TRACK)
    elif provider == 'qobuz' and qobuz_id in catalogs:
        pid = unique('trackid')
    elif provider == 'apple' and text(row['source']) in ('apple music','apple music jp') and unique('albumid') in catalogs:
        pid = unique('trackid')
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


def match(provider, result, rows, protected=(), qobuz_ids=None, field='composer', localized_genres=None):
    if field not in TRACK_VALUE_PROVIDERS or provider not in CATALOG_PROVIDERS:
        raise ValueError('无效曲目元数据来源')
    remote = list(remote_rows(provider, result, protected, field, localized_genres or {}))
    local = [local_row(r, provider, result['catalogs'], (qobuz_ids or {}).get(r['id'])) for r in rows]
    # mora omits disc numbers on single-disc releases. Keep unknown discs
    # unmatched by position when either release indicates multiple discs.
    if provider == 'mora' and {l['disc'] for l in local} == {1} and all(r['disc'] in (0, 1) for r in remote):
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
        return bool(l['isrc'] and r['isrc'] and l['isrc'] != r['isrc'])

    def same_title(l, r):
        return bool(text(l['title']) and text(l['title']) == text(r['title']))

    # Never match by response array index. Each remote row may be used once.
    pending = {}
    multi_disc = len({l['disc'] for l in local}) > 1
    # mora can number all discs consecutively (trackNo 1..N). Translate
    # local disc/track positions only when both numbering schemes are complete.
    # The remote list order is not evidence of a match.
    global_positions = {}
    if (provider == 'mora' and multi_disc and len(remote) >= len(local) and all(not r['disc'] for r in remote)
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
        if not candidates:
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
                         if ((provider == 'mora' and multi_disc and not r['disc']) or
                             (provider == 'apple' and len(local) != len(remote)))
                         and unique_audio(l,r)]
            if len(alternate)==1:
                candidates=alternate
            else:
                candidates=[i for i in positions if compatible(l,remote[i]) and
                            (duration_matches(l,remote[i]) or (same_title(l,remote[i]) and not identity_conflict(l,remote[i])))]
        if len(candidates)==1 and compatible(l,remote[candidates[0]]):
            pending[l['id']]=candidates[0]
    counts = Counter(pending.values())
    out = []
    for l in local:
        i = pending.get(l['id'])
        r = remote[i] if i is not None and counts[i]==1 else None
        out.append(dict(id=l['id'], title=l['title'], disc=l['disc'], track=l['track'], matched=r is not None, **{field: r['values'] if r else []}))
    return out
