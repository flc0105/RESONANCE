"""Artist identity and derived track membership; never changes source tags."""
import json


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
        # Resolve once when rules are saved; membership always points directly at an identity.
        resolved = {}
        for name in aliases:
            target, seen = name, set()
            while target in aliases:
                if target in seen:
                    raise ValueError('Artist aliases contain a cycle')
                seen.add(target)
                target = aliases[target]
            resolved[name] = target
        self.config = dict(separators=separators, protected_names=protected, aliases=resolved)
        self.separators = sorted(separators, key=len, reverse=True)
        self.protected = sorted(protected, key=len, reverse=True)
        self.aliases = resolved

    def split(self, value):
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
                    result.append(name)
                pos += len(sep)
                start = pos
            else:
                pos += 1
        if name := value[start:].strip():
            result.append(name)
        return result

    def resolve(self, track):
        # The index already stores each original tag value separately, including MP4/ID3.
        values = [v for k, v in json.loads(track['tags'] or '[]') if k.casefold() in ('artist', '©art', 'tpe1')]
        if not values:
            values = [track['artist'] or 'Unknown Artist']
        names = [self.aliases.get(name, name) for value in values for name in self.split(value)]
        return list(dict.fromkeys(names or ['Unknown Artist']))


class ArtistIndex:
    def __init__(self, library, rules):
        self.library = library
        self.rules = rules
        with library.db() as c:
            c.executescript('''
                CREATE TABLE IF NOT EXISTS artists (
                    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
                    pinned INTEGER NOT NULL DEFAULT 0,
                    artwork_key TEXT, extension TEXT, filename TEXT);
                CREATE TABLE IF NOT EXISTS track_artists (
                    artist_id INTEGER NOT NULL REFERENCES artists(id),
                    track_id TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
                    PRIMARY KEY(artist_id, track_id)) WITHOUT ROWID;
                CREATE INDEX IF NOT EXISTS ix_track_artists_track ON track_artists(track_id);
                CREATE INDEX IF NOT EXISTS ix_artists_artwork ON artists(artwork_key);
            ''')
            # Rebuild from the authoritative settings at startup, including interrupted saves.
            self.rebuild(c, rules)

    @staticmethod
    def require(c, identity):
        row = c.execute('SELECT * FROM artists WHERE id=?', (parse_artist_id(identity),)).fetchone()
        if row is None:
            raise KeyError('Artist not found')
        return row

    @staticmethod
    def ensure(c, name):
        row = c.execute('SELECT id FROM artists WHERE name=?', (name,)).fetchone()
        return row[0] if row else c.execute('INSERT INTO artists(name) VALUES(?)', (name,)).lastrowid

    def memberships(self, c, track, rules, identities):
        for name in rules.resolve(track):
            if name not in identities:
                identities[name] = self.ensure(c, name)
            yield identities[name], track['id']

    def replace_track(self, c, track):
        c.execute('DELETE FROM track_artists WHERE track_id=?', (track['id'],))
        c.executemany('INSERT INTO track_artists(artist_id,track_id) VALUES(?,?)',
                      self.memberships(c, track, self.rules, {}))

    def rebuild(self, c, rules):
        c.execute('DELETE FROM track_artists')
        identities = dict(c.execute('SELECT name,id FROM artists'))
        c.executemany('INSERT INTO track_artists(artist_id,track_id) VALUES(?,?)',
                      (membership for track in c.execute('SELECT id,artist,tags FROM tracks')
                       for membership in self.memberships(c, track, rules, identities)))

    def apply_rules(self, c, rules):
        # Apply personal attributes only for newly changed merges, never during ordinary indexing.
        # A new display name can reuse an existing identity; existing target identity wins.
        groups = {}
        for source, target in rules.aliases.items():
            if self.rules.aliases.get(source, source) != target:
                groups.setdefault(target, []).append(source)
        for target, sources in groups.items():
            candidates = [row for source in sources if (row := c.execute('SELECT * FROM artists WHERE name=?', (source,)).fetchone())]
            dst = c.execute('SELECT * FROM artists WHERE name=?', (target,)).fetchone()
            if dst is None:
                if not candidates:
                    continue
                # Prefer the previous canonical identity when its display name changes.
                dst = next((row for row in candidates if row['name'] not in self.rules.aliases), candidates[0])
                c.execute('UPDATE artists SET name=? WHERE id=?', (target, dst['id']))
            old_name = dst['name']
            for src in candidates:
                if src['id'] == dst['id'] or self.rules.aliases.get(src['name']) == old_name:
                    continue
                # Keep the source identity dormant so removing the rule can restore it.
                # Prefer the target's avatar; inherit the source's only when it has none.
                image = dst if dst['artwork_key'] else src
                c.execute('UPDATE artists SET pinned=?, artwork_key=?, extension=?, filename=? WHERE id=?',
                          (bool(src['pinned'] or dst['pinned']), image['artwork_key'], image['extension'], image['filename'], dst['id']))
                dst = c.execute('SELECT * FROM artists WHERE id=?', (dst['id'],)).fetchone()
        self.rebuild(c, rules)

    @staticmethod
    def facets(c):
        return [dict(row) for row in c.execute('''
            SELECT a.id,a.name,a.pinned,a.artwork_key,count(*) AS count,max(t.cover) AS cover
            FROM artists a JOIN track_artists m ON m.artist_id=a.id
            JOIN tracks t ON t.id=m.track_id WHERE t.available=1
            GROUP BY a.id ORDER BY a.pinned DESC,a.name COLLATE NOCASE,a.name''')]

    @staticmethod
    def count(c):
        return c.execute('''SELECT count(DISTINCT m.artist_id) FROM track_artists m
            JOIN tracks t ON t.id=m.track_id WHERE t.available=1''').fetchone()[0]

    def set_pin(self, identity, pinned):
        if not isinstance(pinned, bool):
            raise ValueError('Boolean pinned required')
        with self.library.db() as c:
            c.execute('BEGIN IMMEDIATE')
            self.require(c, identity)
            c.execute('UPDATE artists SET pinned=? WHERE id=?', (pinned, identity))
        return {'pinned': pinned}
