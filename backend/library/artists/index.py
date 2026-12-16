"""Artist identity and derived track membership."""
from backend.library.tracks import repository as tracks_repo
import json
from backend.core.identity import ident
from backend.library.artists.rules import ArtistRules, name_key, parse_artist_id
from backend.library.artists.schema import initialize
from backend.library.artists import repository as repo

class ArtistIndex:
    def __init__(self, database, rules):
        self.database = database
        self.rules = rules
        with database.connect() as c:
            initialize(c)
            # Rebuild from the authoritative settings at startup, including interrupted saves.
            self.rebuild(c, rules)

    @staticmethod
    def require(c, identity):
        row = repo.get_identity(c,parse_artist_id(identity))
        if row is None:
            raise KeyError('Artist not found')
        return row

    @staticmethod
    def require_visible(c, identity):
        row=ArtistIndex.require(c,identity)
        if repo.hidden_by_library(c,row['id']): raise KeyError('Artist not found')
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
                for row in repo.credit_members(c, table, batch):
                    members.setdefault(row['track_id'], {})[row['name']] = row['id']
                for tid, track in batch.items():
                    result.setdefault(tid, {})[field] = self.credit_parts(track, primary, members.get(tid, {}))
        return result

    def register_search(self, c, keyword, normalize):
        rank, artist_rank = self.rules.search_rankers(keyword, normalize)
        c.create_function('search_rank', 1, rank, deterministic=True)
        c.create_function('artist_search_rank', 1, artist_rank, deterministic=True)

    def replace_track(self, c, track):
        identities = {}
        for table, primary in (('track_artists', False), ('primary_track_artists', True)):
            repo.delete_track_memberships(c, table, track['id'])
            repo.insert_memberships(c, table, self.memberships(c, track, self.rules, identities, primary))

    def rebuild(self, c, rules):
        identities = dict(repo.identity_map(c))
        for table, primary in (('track_artists', False), ('primary_track_artists', True)):
            repo.clear_memberships(c, table)
            repo.insert_memberships(c, table,
                                    (membership for track in tracks_repo.all_credit_rows(c)
                                     for membership in self.memberships(c, track, rules, identities, primary)))

    def merge_plan(self, c, rules):
        from backend.library.indexes.composers.service import refresh
        refresh(c, self)
        rows = list(repo.all_identities(c))
        by_name = {r['name']: r for r in rows}
        groups = {}
        for row in rows:
            name = row['name']
            target = rules.canonical(name)
            if target != name and self.rules.canonical(name) != target:
                groups.setdefault(target, []).append(dict(repo.merge_identity(c, row), previous_target=self.rules.canonical(name)))
        result = []
        for target, sources in groups.items():
            dst = repo.merge_identity(c, by_name[target]) if target in by_name else None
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
            repo.update_merged_identity(c, target, any(r['pinned'] for r in candidates if r['id'] in group['contributors']),
                                        *(image[k] if image else None for k in ('artwork_key','extension','filename')))
            if any(r['composer_pinned'] for r in candidates if r['id'] in group['contributors']):
                repo.pin_composer(c, target)
            ArtistArtwork.inherit_presentation(c, target, presentation, image['artwork_key'] if image else None)
        self.rebuild(c, rules)
        from backend.library.indexes.composers.repository import invalidate
        invalidate(c)

    def set_pin(self, identity, pinned, role='artist'):
        if role not in ('artist', 'composer'):
            raise ValueError('Invalid artist role')
        if not isinstance(pinned, bool):
            raise ValueError('Boolean pinned required')
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            from backend.library.indexes.composers.service import refresh
            refresh(c,self)
            self.require_visible(c, identity)
            if role == 'composer':
                if pinned:
                    repo.pin_composer(c, identity)
                else:
                    repo.unpin_composer(c, identity)
            else:
                repo.set_artist_pin(c, identity, pinned)
        return {'pinned': pinned}
