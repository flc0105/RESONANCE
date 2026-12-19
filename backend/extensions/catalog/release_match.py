"""Release identity, search evidence and candidate arbitration for Catalog."""
import json
from collections import Counter, defaultdict

from backend.metadata.track import isrc_tags, isrc_value
from .contracts import ProductMatch
from .product_facts import (ProductFacts, TrackMapping, local_row, disc_positions, field_isrc,
                            positive, text, same_name, product_upc, audio_compatible, duration_compatible)


def native_pairs(local, remote, local_identity, remote_identity):
    """Pair original identities only when unique on both sides."""
    identities = [(row, local_identity(row)) for row in local]
    counts = Counter(identity for _, identity in identities if identity)
    by_id = defaultdict(list)
    for row in remote:
        identity = remote_identity(row)
        if identity:
            by_id[identity].append(row)
    return [(row, by_id[identity][0]) for row, identity in identities
            if identity and counts[identity] == 1 and len(by_id[identity]) == 1]


def classify_release(local_count, pairs, compatible, guess=None):
    """An exact identity covers every local track, including purchased subsets."""
    if local_count and len(pairs) == local_count and all(compatible(l, r) for l, r in pairs):
        return ProductMatch.EXACT.value
    if guess is not None and guess():
        return ProductMatch.BEST_GUESS.value
    return None


def same_release_names(local, result, title_key=text):
    return bool(title_key(local.get('album')) and title_key(local.get('album')) == title_key(result.get('title'))
                and same_name(local.get('artist'), result.get('artist')))


def same_release_summary(local, result, count, *, number=positive, title_key=text):
    return number(result.get('tracks')) == count and same_release_names(local, result, title_key)


def normalized_gtin(value):
    code = product_upc(value)
    if not code or len(code) not in (8, 12, 13, 14):
        return None
    if sum(int(n) * (1 if i % 2 == 0 else 3) for i, n in enumerate(reversed(code))) % 10:
        return None
    return code.zfill(14)


def recording_rows(product):
    mapped_isrc = 'isrc' in product.cfg['mapping']['track']
    return [dict(facts, recording_isrc=(field_isrc(product.field(row, 'isrc'))
                                       if mapped_isrc else isrc_value(facts['isrc'])))
            for row, facts in product.tracks()]


def product_match(cfg, result, local, *, audio_spec=None, title_key=text, product=None):
    """Complete-product evidence. Native identity is stronger than recording identity.

    ISRCs come from original tags, not editable overlays or remote fallback values.
    Do not use the weaker positional fallback of the metadata extraction matcher
    as evidence of a release identity. A guess needs a complete release layout.
    """
    rows = (local or {}).get('trackRows') or []
    if not rows or not result.get('raw') or not result.get('catalogs'):
        return None
    try:
        product = ProductFacts.for_response(cfg, result['raw'], product)
        source_tracks = product.rows
        remote = recording_rows(product)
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
    mapping = TrackMapping(cfg['matching']['remoteTrack'])
    remote_audio = {mapping.identity(r): audio_spec(r) for r in source_tracks} if audio_spec else {}

    def compatible(l, r, *, guess=False):
        if not duration_compatible(l['duration'], r['duration']):
            return False
        original, online = local_isrc[l['id']], r['recording_isrc']
        if original and online and original != online:
            return False
        if audio_spec:
            raw = local_by_id[l['id']]
            spec = remote_audio.get(r['id'], {})
            # A guess must distinguish the lossless edition; an exact native
            # identity only rejects conflicts in available audio evidence.
            if not audio_compatible(raw, spec, required=('bits', 'rate') if guess else ()):
                return False
        return True

    pairs = native_pairs(originals, remote, lambda r: r['provider_id'], lambda r: r['id'])

    def guess():
        # A contradictory native ID for this same product is not a recording guess.
        if any(r['provider_id'] for r in originals) or len(rows) != len(remote) or any(not tid or count != 1 for tid, count in ids.items()):
            return False
        if not same_release_names(local, result, title_key):
            return False
        lp, rp = disc_positions(originals), disc_positions(remote)
        if not lp or not rp or set(lp.values()) != set(rp.values()):
            return False
        remote_by_position = {rp[(r['disc'], r['track'])]: r for r in remote}
        matches = 0
        for l in originals:
            r = remote_by_position[lp[(l['disc'], l['track'])]]
            if not compatible(l, r, guess=True):
                return False
            if local_isrc[l['id']] and local_isrc[l['id']] == r['recording_isrc']:
                matches += 1
            elif not (same_name(l['title'], r['title']) and l['duration'] and r['duration']):
                return False
        return bool(matches)

    return classify_release(len(rows), pairs, compatible, guess)


def search_product_match(cfg, result, local, *, complete=False, load_cached=None, audio_spec=None, title_key=text, product=None):
    """Use summary evidence only when complete track evidence is unavailable.

    Cached details are evidence for the same product, not a source of new search
    display fields. A known conflict never falls back to a weaker guess.
    """
    rows = (local or {}).get('trackRows') or []
    if not cfg or not rows:
        return None
    if complete:
        return product_match(cfg, result, local, audio_spec=audio_spec, title_key=title_key, product=product)
    cached = None
    cached_product = ProductFacts(cfg)
    if load_cached is not None:
        try:
            cached = load_cached(cached_product)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
            pass
    try:
        originals = [local_row(row, cfg, result['catalogs']) for row in rows]
        positions = disc_positions(originals)
        if len({r['id'] for r in originals}) != len(rows):
            return None
        # A complete cached product must pass the same strict check as a preview.
        # A negative result is not permission to fall back to title-only evidence.
        cached_match = product_match(cfg, cached, local, audio_spec=audio_spec, title_key=title_key, product=cached_product) if cached else None
        if cached and not cached_match:
            return None
        if cached_match != ProductMatch.EXACT.value:
            if not positions or not same_release_summary(local, result, len(rows), title_key=title_key):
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
            product = ProductFacts.for_response(cfg, result['raw'], product)
            source_tracks = product.rows
            remote = recording_rows(product)
            local_by_pos = {(r['disc'], r['track']): (r, row) for r, row in zip(originals, rows)}
            local_by_native = {r['provider_id']: (r, row) for r, row in zip(originals, rows) if r['provider_id']}
            # A partial response cannot establish release-wide numbering; only
            # compare explicit positions or original native track identifiers.
            mapping = TrackMapping(cfg['matching']['remoteTrack'])
            remote_audio = {mapping.identity(r): audio_spec(r) for r in source_tracks} if audio_spec else {}
            seen = set()
            for r in remote:
                pos = (r['disc'], r['track'])
                if not all(pos):
                    if r['recording_isrc']:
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
                original, online = next(iter(isrc_tags(row)), ''), r['recording_isrc']
                if original and online and original != online:
                    return None
                if not duration_compatible(l['duration'], r['duration']):
                    return None
                if (cached_match != ProductMatch.EXACT.value and not (original and original == online)
                        and text(l['title']) and text(r['title']) and text(l['title']) != text(r['title'])):
                    return None
                if not audio_compatible(row, remote_audio.get(r['id'], {})):
                    return None
        return cached_match or ProductMatch.BEST_GUESS.value
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        return None


def unique_product_matches(hits, local=None, *, guess=None):
    """Label at most one candidate; evaluate summary fallback only without exact evidence."""
    exact = [r for r in hits if r.get('match') == ProductMatch.EXACT.value]
    if not exact and guess is not None:
        for hit in hits:
            if guess(hit):
                hit['match'] = ProductMatch.BEST_GUESS.value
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
