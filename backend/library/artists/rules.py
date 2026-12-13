"""Artist identity and derived track membership; never changes source tags."""
import json
import unicodedata


def name_key(value):
    return unicodedata.normalize('NFC', value.strip()).casefold()


def parse_artist_id(value):
    try:
        result = int(value)
    except (ValueError, TypeError, OverflowError):
        raise ValueError('Invalid artist ID') from None
    if isinstance(value, bool) or not isinstance(value, (int, str)) or not 0 < result <= 2**63-1:
        raise ValueError('Invalid artist ID')
    return result


class ArtistRules:
    def __init__(self, config=None):
        if config is None:
            config = {}
        if not isinstance(config, dict):
            raise ValueError('Invalid artist rules')

        def names(key, trim=False):
            values = config.get(key, [])
            if not isinstance(values, list) or any(not isinstance(v, str) for v in values):
                raise ValueError('Invalid ' + key)
            return list(dict.fromkeys(v.strip() if trim else v for v in values if (v.strip() if trim else v)))

        separators = names('separators')
        protected = names('protected_names', True)
        aliases = config.get('aliases', {})
        if not isinstance(aliases, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in aliases.items()):
            raise ValueError('Invalid artist aliases')
        aliases = {k.strip(): v.strip() for k, v in aliases.items() if k.strip() and v.strip() and k.strip() != v.strip()}
        # Only explicit aliases are normalized; unrelated identities retain their spelling.
        by_key = {}
        for source, target in aliases.items():
            key = name_key(source)
            if key in by_key and by_key[key] != target:
                raise ValueError('同一别名只能归并到一个艺术家')
            by_key[key] = target
        resolved = {}
        for name in aliases:
            target, seen = name, set()
            while name_key(target) in by_key:
                key = name_key(target)
                if key in seen:
                    raise ValueError('Artist aliases contain a cycle')
                seen.add(key)
                target = by_key[key]
                # A spelling-only alias names its own canonical identity, not a cycle.
                if name_key(target) == key:
                    break
            resolved[name] = target
        self.config = dict(separators=separators, protected_names=protected, aliases=resolved)
        self.separators = sorted(separators, key=len, reverse=True)
        self.protected = sorted(protected, key=len, reverse=True)
        self.aliases = resolved
        self.normalized_aliases = {name_key(k): v for k, v in resolved.items()}

    def canonical(self, name):
        return self.normalized_aliases.get(name_key(name), name)

    NO_MATCH = 5

    def search_rankers(self, keyword, normalize):
        """One literal name/alias matcher for global and scoped library searches."""
        def rank(value):
            value = normalize(value or '')
            if value == keyword: return 0
            if value.startswith(keyword): return 1
            if keyword in value: return 2
            return self.NO_MATCH

        aliases = {}
        for alias, canonical in self.aliases.items():
            aliases[canonical] = min(aliases.get(canonical, self.NO_MATCH), rank(alias))

        def artist_rank(name):
            return min(rank(name), aliases.get(name, self.NO_MATCH))

        return rank, artist_rank

    def aliases_for(self, name):
        return [alias for alias, target in self.aliases.items() if target == name]

    def split_spans(self, value):
        # At each name boundary, try protected names before matching literal separators.
        result, start, pos = [], 0, 0
        while pos < len(value):
            if not value[start:pos].strip():
                for name in self.protected:
                    end = pos + len(name)
                    if value.startswith(name, pos) and (not value[end:].strip() or any(value.startswith(s, end) or value[end:].lstrip().startswith(s) for s in self.separators)):
                        pos = end
                        break
                else:
                    name = None
                if name is not None:
                    continue
            sep = next((s for s in self.separators if value.startswith(s, pos)), None)
            if sep is not None:
                if name := value[start:pos].strip():
                    left = start + len(value[start:pos]) - len(value[start:pos].lstrip())
                    result.append((left, left + len(name)))
                pos += len(sep)
                start = pos
            else:
                pos += 1
        if name := value[start:].strip():
            left = start + len(value[start:]) - len(value[start:].lstrip())
            result.append((left, left + len(name)))
        return result

    def split(self, value):
        return [value[start:end] for start, end in self.split_spans(value)]

    def values(self, track, primary=False):
        # The index already stores each original tag value separately, including MP4/ID3.
        tags = json.loads(track['tags'] or '[]')
        if primary:
            values = [v for k, v in tags if k.casefold() in ('albumartist', 'album artist', 'aart', 'tpe2') and v.strip()]
            # The scanner falls back to ARTIST when no album artist is present.
            # Preserve separate original ARTIST values in that case.
            stored = track['albumartist'] if 'albumartist' in track.keys() else None
            if not values and stored and stored != track['artist']:
                values = [stored]
        else:
            values = []
        if not values:
            values = [v for k, v in tags if k.casefold() in ('artist', '©art', 'tpe1')]
            if not values:
                values = [track['artist'] or 'Unknown Artist']
        return values

    def resolve(self, track, primary=False):
        names = [self.canonical(name) for value in self.values(track, primary) for name in self.split(value)]
        return list(dict.fromkeys(names or ['Unknown Artist']))
