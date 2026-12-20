"""Regression coverage for derived indexes and remaining persistence boundaries."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.library.service import Library
from backend.library.indexes.genres import repository as genres
from backend.library.indexes.composers import repository as composers
from backend.extensions.metadata_cache import MetadataCache


class ReadModelBoundaryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.lib = Library(base / 'data', base / 'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(self.lib.data.parent / 'fixture-root')))
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c, dict(id='a', library_id='root', rel='a.flac', title='Song',
                artist='Artist', albumartist='Artist', album='Album', album_id='album',
                codec='FLAC', available=1, tags=json.dumps([['GENRE','Pop'],['COMPOSER','Writer']]),
                search='song artist album', duration=60))

    def snapshot(self, *tables):
        with self.lib.database.connect() as c:
            return {t: sorted((tuple(r) for r in c.execute('SELECT * FROM '+t)), key=repr) for t in tables}

    def test_genre_refresh_failure_restores_old_memberships_and_dirty_flag(self):
        from backend.metadata.repository import upsert_track
        with self.lib.database.connect() as c:
            upsert_track(c, 'a', {'meta': {'genre': ['Pop']}, 'sources': {'genre': 'custom'}})
        self.assertEqual(self.lib.discovery.genres()[0]['id'], 'pop')
        with self.lib.database.connect() as c:
            upsert_track(c, 'a', {'meta': {'genre': ['Rock']}, 'sources': {'genre': 'custom'}})
        tables = ('genre_dirty','album_genres','track_genres')
        before = self.snapshot(*tables)
        original = genres.insert_tracks
        def fail(c, memberships):
            original(c, memberships)
            raise sqlite3.OperationalError('injected genre failure')
        with patch.object(genres,'insert_tracks',side_effect=fail):
            with self.assertRaisesRegex(sqlite3.OperationalError,'injected'):
                self.lib.discovery.genres()
        self.assertEqual(self.snapshot(*tables), before)
        self.assertEqual({r['id']: (r['albums'], r['tracks']) for r in self.lib.discovery.genres()},
                         {'pop': (1, 0), 'rock': (0, 1)})

    def test_composer_refresh_failure_rolls_back_new_identity_and_memberships(self):
        self.assertEqual(self.lib.artist_queries.facets('composer')[0]['name'], 'Writer')
        with self.lib.database.connect() as c:
            c.execute('UPDATE tracks SET tags=? WHERE id=?', (json.dumps([['COMPOSER','New Writer']]),'a'))
        tables = ('artists','composer_dirty','track_composers')
        before = self.snapshot(*tables)
        original = composers.insert_memberships
        def fail(c, memberships):
            original(c, memberships)
            raise sqlite3.OperationalError('injected composer failure')
        with patch.object(composers,'insert_memberships',side_effect=fail):
            with self.assertRaisesRegex(sqlite3.OperationalError,'injected'):
                self.lib.artist_queries.facets('composer')
        self.assertEqual(self.snapshot(*tables), before)
        self.assertEqual(self.lib.artist_queries.facets('composer')[0]['name'], 'New Writer')

    def test_cache_participates_in_caller_rollback_and_preserves_no_replace(self):
        cache = MetadataCache(self.lib.data)
        cache.save('apple','123','catalog','jp',b'original',{'source':'original'})
        with cache.db() as c:
            cache.put(c,'apple','123','catalog','jp',b'ignored',replace=False)
        self.assertEqual(cache.load('apple','123','catalog','jp'),(b'original',{'source':'original'}))
        with self.assertRaisesRegex(RuntimeError,'rollback'):
            with cache.db() as c:
                cache.put(c,'apple','123','catalog','jp',b'changed')
                cache.put(c,'apple','456','catalog','jp',b'new')
                raise RuntimeError('rollback')
        self.assertEqual(cache.load('apple','123','catalog','jp'),(b'original',{'source':'original'}))
        with self.assertRaises(FileNotFoundError):
            cache.load('apple','456','catalog','jp')

