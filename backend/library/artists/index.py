"""Artist identity and derived track membership."""
import json
from backend.core.identity import ident
from backend.library.artists.rules import ArtistRules, name_key, parse_artist_id
from backend.library.artists.schema import ARTIST_SCHEMA
from backend.library.artists import repository as repo

class ArtistIndex:
    def __init__(self, library, rules):
        self.library = library
        self.rules = rules
        with library.database.connect() as c:
            c.executescript(ARTIST_SCHEMA)
            # Rebuild from the authoritative settings at startup, including interrupted saves.
            self.rebuild(c, rules)

    @staticmethod
    def require(c, identity):
        row = repo.get_identity(c,parse_artist_id(identity))
        if row is None:
            raise KeyError('Artist not found')
        return row

    @staticmethod
    def ensure(c, name):
        row = repo.identity_by_name(c,name)
        return row[0] if row else repo.insert_identity(c,name)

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
        identities = dict(repo.identity_map(c))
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
        rows = list(repo.all_identities(c))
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
