"""Extract per-song metadata candidates and match the selected release conservatively."""
import json
import re
from collections import Counter
from ...track_meta import split_credit_names, name_key

from ...sources import MORA_TRACK, MORA_PRODUCT
from ..qobuz.tagging import tracks, display_title, track_pos, name
from . import mora

PROVIDERS = {'composer': ('apple', 'mora', 'qobuz'), 'lyricist': ('mora',), 'genre': ('apple',)}
TRACK_FIELDS = {'composer': 'composer', 'lyricist': 'lyricist', 'track_genre': 'genre'}


def text(value):
    return name_key(value) if isinstance(value, str) else ''


def title_parts(value):
    """Separate terminal annotations; keep the base and actual version names."""
    base = text(value).translate(str.maketrans('（）', '()'))
    suffixes = []
    while (part := re.fullmatch(r'(.*?)\s*\(([^()]+)\)\s*', base)):
        base = part.group(1).rstrip()
        suffixes.append(' '.join(part.group(2).split()))
    normalized = []
    for suffix in reversed(suffixes):
        if not normalized or normalized[-1] != suffix:
            normalized.append(suffix)
    return base, tuple(normalized)


def annotation_match(provider, local_title, remote_title):
    lb, ls = title_parts(local_title)
    rb, rs = title_parts(remote_title)
    if not lb or lb != rb:
        return False
    if ls == rs:
        return True
    # Only an omitted presentation annotation is interchangeable; different
    # remix/live/edition names remain distinct recordings.
    shorter, longer = (ls, rs) if len(ls) < len(rs) else (rs, ls)
    if longer[:len(shorter)] != shorter:
        return False
    return all(s in ('album version', 'secret track') or
               (provider == 'apple' and longer == rs and s.startswith('with ') and len(s) > 5)
               for s in longer[len(shorter):])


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


def remote_rows(provider, result, protected, field, localized_genres):
    raw = result['raw']
    if provider == 'apple':
        for t in json.loads(raw)['data'][0]['relationships']['tracks']['data']:
            a = t.get('attributes', {})
            yield dict(id=str(t.get('id') or ''), title=a.get('name'), disc=positive(a.get('discNumber')), track=positive(a.get('trackNumber')),
                       isrc=text(a.get('isrc')), duration=positive(a.get('durationInMillis'))/1000, values=(localized_genres.get(str(t.get('id') or ''), []) if field == 'genre' else credit_names(a.get('composerName'), protected)))
    elif provider == 'qobuz':
        for t in tracks(json.loads(raw)):
            disc, track = track_pos(t)
            yield dict(id=str(t.get('id') or ''), title=display_title(t), disc=disc, track=track, isrc=text(t.get('isrc')),
                       duration=positive(t.get('duration')), values=credit_names(name(t, 'composer'), protected))
    else:
        for t in mora.parse_metadata(raw).get('trackList') or []:
            if not isinstance(t, dict):
                continue
            yield dict(id=str(t.get('musicId') or ''), title=t.get('title') or t.get('musicTitle'),
                       disc=positive(t.get('discNumber') or t.get('discNo')), track=positive(t.get('trackNumber') or t.get('trackNo')),
                       isrc=text(t.get('isrc')), duration=positive(t.get('duration')), values=credit_names(t.get('lyrics' if field == 'lyricist' else 'composer'), protected))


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
                duration=row['duration'], isrc=text(unique('isrc') or unique('tsrc')))


def match(provider, result, rows, protected=(), qobuz_ids=None, field='composer', localized_genres=None):
    if field not in PROVIDERS or provider not in PROVIDERS[field]:
        raise ValueError('无效曲目元数据来源')
    remote = list(remote_rows(provider, result, protected, field, localized_genres or {}))
    local = [local_row(r, provider, result['catalogs'], (qobuz_ids or {}).get(r['id'])) for r in rows]
    # mora omits disc numbers on single-disc releases. Keep unknown discs
    # unmatched by position when either release indicates multiple discs.
    if provider == 'mora' and {l['disc'] for l in local} == {1} and all(r['disc'] in (0, 1) for r in remote):
        for r in remote:
            r['disc'] = r['disc'] or 1
    def same_position(l, r):
        return bool(l['track'] and l['track'] == r['track'] and l['disc'] == r['disc'])

    def compatible(l, r):
        lt, rt = text(l['title']), text(r['title'])
        if not lt:
            return False
        if lt != rt:
            # Title annotations require verified position and both durations,
            # including mora's validated continuous numbering across discs.
            position = same_position(l, r) or (global_positions and
                                              r['track'] == global_positions.get(l['id']))
            if not (position and l['duration'] and r['duration'] and
                    annotation_match(provider, lt, rt)):
                return False
        if l['isrc'] and r['isrc'] and l['isrc'] != r['isrc']:
            return False
        if l['duration'] and r['duration'] and abs(l['duration']-r['duration']) > 3:
            return False
        return True
    # Never match by index. Each remote row can be assigned to at most one local row.
    pending = {}
    # Releases can omit disc numbers (mora) or include extra tracks (Apple).
    # A position-independent match must have unique exact title and duration
    # on both sides; never infer a match from list order or a fuzzy title.
    multi_disc = len({l['disc'] for l in local}) > 1
    # mora can number all discs consecutively (trackNo 1..N). Translate
    # local disc/track positions only when both numbering schemes are complete.
    # The remote list order is not evidence of a match.
    global_positions = {}
    if (provider == 'mora' and multi_disc and len(remote) >= len(local) and all(not r['disc'] for r in remote)
            and sorted(r['track'] for r in remote) == list(range(1, len(remote)+1))):
        ordered = sorted(local, key=lambda l: (l['disc'], l['track'] or 0))
        discs = sorted({l['disc'] for l in local})
        if (discs == list(range(1, len(discs)+1)) and all(
                [l['track'] for l in ordered if l['disc'] == d] == list(range(1, sum(l['disc'] == d for l in local)+1))
                for d in discs)):
            global_positions = {l['id']: i for i, l in enumerate(ordered, 1)}
    def exact_audio(l, r):
        return bool(l['duration'] and r['duration'] and compatible(l, r))

    def unique_audio(l, r):
        return (exact_audio(l, r)
                and sum(exact_audio(l, other) for other in remote) == 1
                and sum(exact_audio(other, r) for other in local) == 1)

    for l in local:
        candidates = [i for i,r in enumerate(remote) if l['provider_id'] and l['provider_id']==r['id']]
        if not candidates:
            candidates = [i for i,r in enumerate(remote) if l['isrc'] and l['isrc']==r['isrc']]
        if not candidates:
            candidates = [i for i,r in enumerate(remote) if same_position(l,r) and compatible(l,r)]
        if not candidates and global_positions:
            candidates = [i for i,r in enumerate(remote) if r['track']==global_positions.get(l['id']) and compatible(l,r)]
        if not candidates:
            candidates = [i for i,r in enumerate(remote)
                          if ((provider == 'mora' and multi_disc and not r['disc'])
                              or (provider == 'apple' and len(local) != len(remote)))
                          and unique_audio(l, r)]
        if len(candidates)==1 and compatible(l,remote[candidates[0]]):
            pending[l['id']]=candidates[0]
    counts = Counter(pending.values())
    out = []
    for l in local:
        i = pending.get(l['id'])
        r = remote[i] if i is not None and counts[i]==1 else None
        out.append(dict(id=l['id'], title=l['title'], disc=l['disc'], track=l['track'], matched=r is not None, **{field: r['values'] if r else []}))
    return out
