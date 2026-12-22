import json
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import patch

from backend.extensions.catalog import mora_lyrics
from backend.extensions.catalog.identifiers import cache_key, normalize_links
from backend.extensions.catalog.results import CatalogError
from backend.library.service import Library
from backend.metadata.album import save_meta
from backend.metadata.read import identifiers_for
from backend.metadata.repository import saved
from backend.metadata.track import field_values
from metadata.test_support import manager_for


PRODUCT_URL = 'https://mora.jp/package/43000011/4580789508790_HD/'


class MoraLyricsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.lib = Library(base / 'data', base / 'config.json')
        with self.lib.database.connect() as c:
            c.execute(
                "INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",
                ('root', 'root', str(self.lib.data.parent / 'fixture-root')),
            )
            for tid, title, number in (('a', 'Song A', 1), ('b', 'Song B', 2)):
                self.lib.indexer.index_track(c, dict(
                    id=tid, library_id='root', rel=tid + '.flac', album_id='album',
                    artist='Artist', albumartist='Artist', album='Album', title=title,
                    disc=1, track=number, available=1, duration=180, source='qobuz',
                    tags='[]', search=title,
                ))
        self.service = manager_for(self.lib)
        records = normalize_links({'mora': PRODUCT_URL}, self.service.metadata.registry)
        save_meta(self.lib, 'album', {}, {}, [], identifier_changes=records)

    def product_data(self):
        return {
            'title': 'Album', 'artistName': 'Artist', 'distPartNo': 'CATALOG',
            'packageId': 'PACKAGE',
            'trackList': [
                {'materialNo': '22563653', 'title': 'Song A', 'trackNo': 1, 'duration': 180, 'isrc': 'JPABC2512345'},
                {'materialNo': '22563654', 'title': 'Song B', 'trackNo': 2, 'duration': 180, 'isrc': 'JPABC2512346'},
            ],
        }

    def lyrics_result(self, **extra):
        return self.service.fetch_metadata({
            'albumId': 'album', 'provider': 'mora_lyrics', 'field': 'lyrics', 'url': PRODUCT_URL,
            **extra,
        })

    def test_existing_mora_identifier_is_the_only_association_and_is_reused(self):
        profile = self.service.policy()
        profile['track']['lyrics'] = ['mora_lyrics']
        self.service.save_settings({'profile': profile})
        context = self.service.metadata_context({'albumId': 'album', 'field': 'lyrics'})
        self.assertEqual(context['links']['mora'], PRODUCT_URL)
        self.assertNotEqual(cache_key('mora_lyrics', PRODUCT_URL, self.service.metadata.registry),
                            cache_key('mora', PRODUCT_URL, self.service.metadata.registry))
        self.assertEqual(self.service.policy()['track']['lyrics'], ['mora_lyrics'])
        details = next(item for item in context['providerDetails'] if item['id'] == 'mora_lyrics')
        self.assertEqual(details['label'], 'mora Lyrics')
        self.assertEqual(details['source'], 'mora')
        self.assertTrue(details['enabled'])
        self.assertIn('mora', self.service.providers({'field': 'identifiers'}))
        self.assertIn('mora_lyrics', self.service.providers({'field': 'identifiers'}))

        association = self.service.associate_metadata({'albumId': 'album', 'links': {'mora': PRODUCT_URL}})
        self.assertEqual(set(association['identifiers']), {'mora'})
        self.assertEqual(association['identifiers']['mora'], {'url': PRODUCT_URL})
        self.assertEqual(association['links'], {'mora': PRODUCT_URL})

    def test_lyrics_batch_keeps_provider_identity_and_saves_shared_source(self):
        profile = self.service.policy()
        for fields in profile.values():
            for field in fields:
                fields[field] = []
        profile['track']['lyrics'] = ['mora_lyrics']
        self.service.save_settings({'profile': profile})
        self.service.associate_metadata({'albumId': 'album', 'links': {'mora_lyrics': PRODUCT_URL}})
        with patch.object(mora_lyrics, 'load_product_metadata', return_value=(self.product_data(), 'packageMeta.jsonp')), \
             patch.object(mora_lyrics, 'fetch_lyrics', return_value='Line one\nLine two'):
            batch = self.service.batch_metadata({'albumId': 'album', 'scope': 'track'})
        self.assertEqual(batch['providerLabels']['mora_lyrics'], 'mora Lyrics')
        self.assertEqual(batch['providerSources']['mora_lyrics'], 'mora')
        self.assertEqual(batch['results']['lyrics']['source'], 'mora_lyrics')
        params = {'albumId': 'album', 'fields': {'album': [], 'track': ['lyrics']}}
        preview = self.service.fill_preview(params)
        self.assertEqual(preview['counts']['track'], 2)
        self.service.fill_apply(dict(params, signature=preview['signature']))
        with self.lib.database.connect() as c:
            self.assertEqual(saved(c, 'a')['sources']['lyrics'], 'mora')
            self.assertEqual(saved(c, 'b')['sources']['lyrics'], 'mora')
            self.assertIn('mora_lyrics', identifiers_for(c, 'album'))

    def test_package_identity_and_track_list_are_cached_once_per_album(self):
        data = self.product_data()
        lyrics = {
            '22563653': '  第一行\n第二行\n',
            '22563654': '第三行\n第四行',
        }
        with patch.object(mora_lyrics, 'load_product_metadata', return_value=(data, 'packageMeta.jsonp')) as load, \
             patch.object(mora_lyrics, 'fetch_lyrics', side_effect=lambda material, referer: lyrics[material]) as fetch, \
             patch.object(mora_lyrics, 'mora_product_ref', wraps=mora_lyrics.mora_product_ref) as product_ref:
            result = self.lyrics_result()
            self.assertTrue(result['trackFieldSupported'])
            rows = {row['id']: row for row in result['trackCredits']}
            self.assertEqual(rows['a']['lyrics'], [lyrics['22563653']])
            self.assertEqual(rows['b']['lyrics'], [lyrics['22563654']])
            self.assertEqual(rows['a']['fieldResult']['status'], 'available')
            self.assertEqual(load.call_count, 1)  # One package URL resolution for the whole album.
            self.assertEqual(fetch.call_count, 2)  # One lyrics request per track.
            self.assertEqual(product_ref.call_count, 2)  # Album-level only; never once per track.

            cached = self.lyrics_result()
            self.assertEqual(cached['cacheOrigin'], 'cache')
            self.assertEqual(load.call_count, 1)
            self.assertEqual(fetch.call_count, 2)

        with self.service.metadata.cache.db() as c:
            rows = list(c.execute('SELECT provider,scope FROM metadata_cache ORDER BY provider,scope'))
        self.assertEqual({row['provider'] for row in rows}, {'mora_lyrics'})
        self.assertEqual({row['scope'] for row in rows}, {'', 'lyrics'})

        changes = [
            {'id': row['id'], 'meta': {'lyrics': row['lyrics']},
             'sources': {'lyrics': 'mora_lyrics'}, 'remove': []}
            for row in result['trackCredits'] if row['matched'] and row['fieldResult']['status'] == 'available'
        ]
        self.service.save_metadata({
            'albumId': 'album', 'links': {'mora_lyrics': PRODUCT_URL}, 'meta': {},
            'sources': {}, 'track_changes': changes,
        })
        with self.lib.database.connect() as c:
            records = identifiers_for(c, 'album')
            self.assertEqual(saved(c, 'a')['meta']['lyrics'], [lyrics['22563653']])
            self.assertEqual(saved(c, 'a')['sources']['lyrics'], 'mora')
            self.assertEqual(saved(c, 'b')['meta']['lyrics'], [lyrics['22563654']])
        self.assertEqual(records, {'mora': {'url': PRODUCT_URL}, 'mora_lyrics': {'url': PRODUCT_URL}})
        self.assertEqual(field_values('lyrics', [lyrics['22563653']]), [lyrics['22563653']])
        self.assertEqual(field_values('lyrics', ['\n  ']), [])

    def test_partial_album_cache_resumes_without_reparsing_package_or_refetching_finished_tracks(self):
        data = self.product_data()
        with patch.object(mora_lyrics, 'load_product_metadata', return_value=(data, 'packageMeta.jsonp')) as load, \
             patch.object(mora_lyrics, 'fetch_lyrics', side_effect=['Lyrics A', OSError('temporary failure')]) as fetch:
            first = self.lyrics_result()
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(load.call_count, 1)
            self.assertTrue(any(row['fieldResult']['status'] == 'unavailable' for row in first['trackCredits']))

        with patch.object(mora_lyrics, 'load_product_metadata', side_effect=AssertionError('package URL must use cache')), \
             patch.object(mora_lyrics, 'fetch_lyrics', return_value='Lyrics B') as fetch:
            second = self.lyrics_result()
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(fetch.call_args.args[0], '22563654')
        rows = {row['id']: row for row in second['trackCredits']}
        self.assertEqual(rows['a']['lyrics'], ['Lyrics A'])
        self.assertEqual(rows['b']['lyrics'], ['Lyrics B'])

    def test_existing_mora_product_cache_is_reused_without_calling_mora_provider(self):
        raw = 'moraCallback(' + json.dumps(self.product_data(), ensure_ascii=False) + ');'
        self.service.metadata.cache.save(
            *cache_key('mora', PRODUCT_URL, self.service.metadata.registry), raw,
        )
        with patch.object(mora_lyrics, 'load_product_metadata', side_effect=AssertionError('network forbidden')), \
             patch.object(mora_lyrics, 'fetch_lyrics', return_value='A\nB'):
            result = self.lyrics_result()
        self.assertEqual(result['trackCredits'][0]['lyrics'], ['A\nB'])
        with self.lib.database.connect() as c:
            self.assertEqual(identifiers_for(c, 'album'), {'mora': {'url': PRODUCT_URL}})

    def test_source_policy_controls_batch_participation_and_uses_the_shared_mora_link(self):
        profile = self.service.policy()
        for fields in profile.values():
            for key in fields:
                fields[key] = []
        self.service.save_settings({'profile': profile})
        with patch.object(mora_lyrics, 'load_product_metadata', side_effect=AssertionError('lyrics are opt-out')):
            result = self.service.batch_metadata({'albumId': 'album', 'scope': 'track'})
        self.assertEqual(result['results'], {})
        self.assertIn('lyrics', result['missing'])

        profile['track']['lyrics'] = ['mora_lyrics']
        self.service.save_settings({'profile': profile})
        self.assertEqual(self.service.policy()['track']['lyrics'], ['mora_lyrics'])

    def test_get_lyrics_request_is_post_and_returns_plain_text_unchanged(self):
        lyrics = '  一行歌词\n第二行歌词\n'
        body = json.dumps({
            'artist': 'Artist', 'lyrics': lyrics, 'morasessionId': None, 'music': 'Writer',
            'resultCode': 'SM0382000', 'title': 'Song', 'words': 'Writer',
        }, ensure_ascii=False)
        headers = Message()
        headers['Content-Type'] = 'application/json; charset=utf-8'

        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def geturl(self): return 'https://mora.jp/getLyrics?materialNo=22563653'
            def read(self, limit): return body.encode('utf-8')

        class Opener:
            request = None
            timeout = None
            def open(self, request, timeout):
                self.request, self.timeout = request, timeout
                response = Response()
                response.headers = headers
                return response

        opener = Opener()
        with patch.object(mora_lyrics, 'build_opener', return_value=opener):
            actual = mora_lyrics.fetch_lyrics('22563653', PRODUCT_URL)
        self.assertEqual(actual, lyrics)
        self.assertEqual(opener.request.get_method(), 'POST')
        self.assertEqual(opener.request.get_header('Accept'), 'application/json')
        self.assertEqual(opener.request.get_header('Accept-language'), 'ja')
        self.assertEqual(opener.request.get_header('X-requested-with'), 'XMLHttpRequest')
        self.assertEqual(opener.request.get_header('Referer'), PRODUCT_URL)
        self.assertEqual(opener.timeout, 40)

    def test_provider_module_does_not_import_the_mora_product_module(self):
        import os
        import subprocess
        import sys
        code = ("import sys; from backend.extensions.catalog import mora_lyrics; "
                "assert 'backend.extensions.catalog.mora' not in sys.modules; "
                "assert callable(mora_lyrics.metadata) and callable(mora_lyrics.lyrics_resource)")
        result = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).resolve().parents[3],
                                env={**os.environ, 'PYTHONPATH': str(Path(__file__).resolve().parents[3])},
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
