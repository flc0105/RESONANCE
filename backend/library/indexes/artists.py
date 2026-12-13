"""Artist identity and derived track membership; never changes source tags."""
import json
import unicodedata
from backend.core.identity import ident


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


class ArtistIndex:
    def __init__(self, library, rules):
        self.library = library
        self.rules = rules
        with library.database.connect() as c:
            c.executescript('''
                CREATE TABLE IF NOT EXISTS artists (
                    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
                    pinned INTEGER NOT NULL DEFAULT 0,
                    artwork_key TEXT, extension TEXT, filename TEXT);
                CREATE TABLE IF NOT EXISTS composer_pins (
                    artist_id INTEGER PRIMARY KEY REFERENCES artists(id) ON DELETE CASCADE);
                CREATE TABLE IF NOT EXISTS track_artists (
                    artist_id INTEGER NOT NULL REFERENCES artists(id),
                    track_id TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
                    PRIMARY KEY(artist_id, track_id)) WITHOUT ROWID;
                CREATE INDEX IF NOT EXISTS ix_track_artists_track ON track_artists(track_id);
                CREATE TABLE IF NOT EXISTS primary_track_artists (
                    artist_id INTEGER NOT NULL REFERENCES artists(id),
                    track_id TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
                    PRIMARY KEY(artist_id, track_id)) WITHOUT ROWID;
                CREATE INDEX IF NOT EXISTS ix_primary_track_artists_track ON primary_track_artists(track_id);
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

    def memberships(self, c, track, rules, identities, primary=False):
        for name in rules.resolve(track, primary):
            if name not in identities:
                identities[name] = self.ensure(c, name)
            yield identities[name], track['id']

    def credit_parts(self, track, primary, identities):
        # Display the original credit, including every literal separator. Album Artist
        # is usually only the first stored tag; never add hidden names to the display.
        field = 'albumartist' if primary else 'artist'
        text = track[field] or ''
        values = self.rules.values(track, primary)
        if text == ' / '.join(values):
            displayed = values
        elif text in values:
            displayed = [text]
        else:
            return []
        parts, offset, cursor = [], 0, 0
        for value in displayed:
            for start, end in self.rules.split_spans(value):
                name = value[start:end]
                identity = identities.get(self.rules.canonical(name))
                if identity is None:
                    continue
                start, end = start + offset, end + offset
                if cursor < start:
                    parts.append({'text': text[cursor:start]})
                parts.append({'text': text[start:end], 'id': identity})
                cursor = end
            offset += len(value) + len(' / ')
        if not parts:
            return []
        if cursor < len(text):
            parts.append({'text': text[cursor:]})
        return parts

    def credits(self, c, tracks):
        # Use indexed membership, not a name search or a query per rendered track.
        # An unavailable track can link only to an identity with a live detail page.
        result = {}
        for i in range(0, len(tracks), 500):
            batch = {t['id']: t for t in tracks[i:i+500]}
            if not batch:
                continue
            for table, primary, field in (('track_artists', False, 'artist_links'),
                                          ('primary_track_artists', True, 'albumartist_links')):
                members = {}
                placeholders = ','.join('?' for _ in batch)
                for row in c.execute(f"""SELECT m.track_id,a.name,a.id FROM {table} m
                    JOIN artists a ON a.id=m.artist_id JOIN tracks t ON t.id=m.track_id
                    WHERE m.track_id IN ({placeholders}) AND (t.available=1 OR EXISTS (
                      SELECT 1 FROM track_artists x JOIN tracks live ON live.id=x.track_id
                      WHERE x.artist_id=a.id AND live.available=1
                      UNION ALL
                      SELECT 1 FROM primary_track_artists x JOIN tracks live ON live.id=x.track_id
                      WHERE x.artist_id=a.id AND live.available=1))""", list(batch)):
                    members.setdefault(row['track_id'], {})[row['name']] = row['id']
                for tid, track in batch.items():
                    result.setdefault(tid, {})[field] = self.credit_parts(track, primary, members.get(tid, {}))
        return result

    def register_search(self, c, keyword, normalize):
        rank, artist_rank = self.rules.search_rankers(keyword, normalize)
        c.create_function('search_rank', 1, rank, deterministic=True)
        c.create_function('artist_search_rank', 1, artist_rank, deterministic=True)

    @staticmethod
    def member_match(table):
        # Membership table names are internal constants at the call sites.
        return f'''EXISTS (SELECT 1 FROM {table} m JOIN artists a ON a.id=m.artist_id
            WHERE m.track_id=tracks.id AND artist_search_rank(a.name)<5)'''

    def replace_track(self, c, track):
        identities = {}
        for table, primary in (('track_artists', False), ('primary_track_artists', True)):
            c.execute(f'DELETE FROM {table} WHERE track_id=?', (track['id'],))
            c.executemany(f'INSERT INTO {table}(artist_id,track_id) VALUES(?,?)',
                          self.memberships(c, track, self.rules, identities, primary))

    def rebuild(self, c, rules):
        identities = dict(c.execute('SELECT name,id FROM artists'))
        for table, primary in (('track_artists', False), ('primary_track_artists', True)):
            c.execute(f'DELETE FROM {table}')
            c.executemany(f'INSERT INTO {table}(artist_id,track_id) VALUES(?,?)',
                          (membership for track in c.execute('SELECT id,artist,albumartist,tags FROM tracks')
                           for membership in self.memberships(c, track, rules, identities, primary)))

    @staticmethod
    def merge_identity(c, row):
        result = dict(row)
        aid = row['id']
        result['tracks'] = c.execute('''SELECT count(DISTINCT m.track_id) FROM (
            SELECT track_id FROM track_artists WHERE artist_id=? UNION
            SELECT track_id FROM primary_track_artists WHERE artist_id=? UNION
            SELECT track_id FROM track_composers WHERE artist_id=?) m JOIN tracks t ON t.id=m.track_id
            WHERE t.available=1''', (aid, aid, aid)).fetchone()[0]
        result['composer_pinned'] = bool(c.execute('SELECT 1 FROM composer_pins WHERE artist_id=?', (aid,)).fetchone())
        presentation = c.execute('SELECT * FROM artist_presentation WHERE artist_id=?', (aid,)).fetchone()
        result['presentation'] = dict(presentation) if presentation else None
        return result

    def merge_plan(self, c, rules):
        from backend.library.indexes.composers import refresh
        refresh(c, self)
        rows = list(c.execute('SELECT * FROM artists ORDER BY id'))
        by_name = {r['name']: r for r in rows}
        groups = {}
        for row in rows:
            name = row['name']
            target = rules.canonical(name)
            if target != name and self.rules.canonical(name) != target:
                groups.setdefault(target, []).append(dict(self.merge_identity(c, row), previous_target=self.rules.canonical(name)))
        result = []
        for target, sources in groups.items():
            dst = self.merge_identity(c, by_name[target]) if target in by_name else None
            source_names = {r['name'] for r in sources}
            active_sources = [r for r in sources if r['previous_target']==r['name'] or r['previous_target'] not in source_names]
            candidates = ([dst] if dst else []) + active_sources
            # Prefer the target and its display settings, then a matching source.
            image = next((r for r in candidates if r['artwork_key']), None)
            key = image['artwork_key'] if image else None
            presentation = next((r for r in candidates if r['presentation'] and r['presentation']['artwork_key'] == key), None)
            result.append({'target':target,'destination':dst,'sources':sources,
                           'artwork':image['id'] if image else None,
                           'presentation':presentation['id'] if presentation else None, 'contributors':[r['id'] for r in candidates]})
        return {'groups':result, 'signature':ident(self.rules.config, rules.config, result)}

    def confirm_plan(self, c, rules, confirmation):
        plan = self.merge_plan(c, rules)
        if not plan['groups']:
            if confirmation is not None:
                raise ValueError('艺术家归并状态已变化，请重新保存')
            return plan, None
        if not isinstance(confirmation, dict) or confirmation.get('signature') != plan['signature']:
            return plan, {'merge_required':[r['name'] for g in plan['groups'] for r in g['sources']], 'merge_plan':plan}
        choices = confirmation.get('choices', {})
        if not isinstance(choices, dict) or set(choices) - {g['target'] for g in plan['groups']}:
            raise ValueError('无效艺术家归并选择')
        for g in plan['groups']:
            options = {r['id']:r for r in ([g['destination']] if g['destination'] else [])+g['sources']}
            choice = choices.get(g['target'], {})
            if not isinstance(choice, dict) or set(choice)-{'artwork','presentation'}:
                raise ValueError('无效艺术家归并选择')
            if 'artwork' in choice:
                if type(choice['artwork']) is not int or choice['artwork'] not in options or not options[choice['artwork']]['artwork_key']:
                    raise ValueError('无效头像选择')
                g['artwork'] = choice['artwork']
            key = options[g['artwork']]['artwork_key'] if g['artwork'] else None
            matching = [r['id'] for r in options.values() if r['presentation'] and r['presentation']['artwork_key']==key]
            if 'artwork' in choice:
                g['presentation'] = next((r for r in matching if r in g['contributors']), matching[0] if matching else None)
            if 'presentation' in choice:
                if type(choice['presentation']) is not int or choice['presentation'] not in matching:
                    raise ValueError('展示设置与头像不匹配')
                g['presentation'] = choice['presentation']
        return plan, None

    def apply_rules(self, c, rules, plan):
        # Preserve the source identity for reversible aliases, including its original artwork.
        from backend.media.artist_artwork import ArtistArtwork
        for group in plan['groups']:
            target = self.ensure(c, group['target'])
            candidates = ([group['destination']] if group['destination'] else []) + group['sources']
            image = next((r for r in candidates if r['id']==group['artwork']), None)
            presentation = next((r['presentation'] for r in candidates if r['id']==group['presentation']), None)
            c.execute('UPDATE artists SET pinned=?,artwork_key=?,extension=?,filename=? WHERE id=?',
                      (any(r['pinned'] for r in candidates if r['id'] in group['contributors']), *(image[k] if image else None for k in ('artwork_key','extension','filename')), target))
            if any(r['composer_pinned'] for r in candidates if r['id'] in group['contributors']):
                c.execute('INSERT INTO composer_pins(artist_id) VALUES(?) ON CONFLICT DO NOTHING',(target,))
            ArtistArtwork.inherit_presentation(c, target, presentation, image['artwork_key'] if image else None)
        self.rebuild(c, rules)
        from backend.library.indexes.composers import invalidate
        invalidate(c)

    @staticmethod
    def facets(c, scope='primary', identity=None, *, pinned=False, sort='', identities=None):
        if scope not in ('primary', 'all', 'composer'):
            raise ValueError('Invalid artist scope')
        # Discovery and card counts share the same membership scope.
        membership_filter = ' WHERE artist_id=:identity' if identity is not None else ''
        args = {'identity':parse_artist_id(identity)} if identity is not None else {}
        if identities is not None:
            if not identities: return []
            if identity is not None: raise ValueError('Conflicting artist filters')
            names = [f'artist{i}' for i in range(len(identities))]
            args.update(zip(names, map(parse_artist_id, identities)))
            membership_filter = ' WHERE artist_id IN ('+','.join(':'+name for name in names)+')'
        table = 'track_composers' if scope == 'composer' else 'primary_track_artists'
        members = f'SELECT artist_id,track_id FROM {table}'+membership_filter
        if scope == 'all':
            members += ' UNION SELECT artist_id,track_id FROM track_artists'+membership_filter
        if sort not in ('','plays','count'): raise ValueError('Invalid artist sort')
        pin_value = 'EXISTS (SELECT 1 FROM composer_pins cp WHERE cp.artist_id=a.id)' if scope == 'composer' else 'a.pinned'
        pinned_filter = f' AND {pin_value}=1' if pinned else ''
        sort_order = {'': '', 'plays': 'total_plays DESC,',
                      'count': 'count DESC,' if scope == 'composer' else 'album_count DESC,'}[sort]
        return [dict(row) for row in c.execute(f'''
            WITH members AS ({members}), plays AS (SELECT track_id,count(*) AS n FROM play_events WHERE counted_at IS NOT NULL GROUP BY track_id)
            SELECT a.id,a.name,{pin_value} AS pinned,a.artwork_key,count(*) AS count,
                count(DISTINCT t.album_id) AS album_count,max(t.cover) AS cover,
                sum(coalesce(plays.n,0)) AS total_plays
            FROM artists a JOIN members m ON m.artist_id=a.id
            JOIN tracks t ON t.id=m.track_id LEFT JOIN plays ON plays.track_id=t.id
            WHERE t.available=1{pinned_filter}
            GROUP BY a.id ORDER BY pinned DESC,{sort_order}a.name COLLATE NOCASE,a.name,a.id''',args)]

    @staticmethod
    def count(c):
        return c.execute('''SELECT count(DISTINCT m.artist_id) FROM primary_track_artists m
            JOIN tracks t ON t.id=m.track_id WHERE t.available=1''').fetchone()[0]

    def set_pin(self, identity, pinned, role='artist'):
        if role not in ('artist', 'composer'):
            raise ValueError('Invalid artist role')
        if not isinstance(pinned, bool):
            raise ValueError('Boolean pinned required')
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            self.require(c, identity)
            if role == 'composer':
                if pinned:
                    c.execute('INSERT INTO composer_pins(artist_id) VALUES(?) ON CONFLICT DO NOTHING', (identity,))
                else:
                    c.execute('DELETE FROM composer_pins WHERE artist_id=?', (identity,))
            else:
                c.execute('UPDATE artists SET pinned=? WHERE id=?', (pinned, identity))
        return {'pinned': pinned}
