"""mora catalog format and original identity evidence from real response fields."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.extensions.catalog import mora
from backend.extensions.catalog.contracts import ProductMatch
from backend.extensions.online_metadata_manager.service import MetadataManager
from metadata.test_support import manager_for
from backend.library.service import Library
from backend.library.sources import MORA_MARKER, MORA_TRACK, MORA_PRODUCT


TITLE = 'おもかげ (produced by Vaundy)'
ARTIST = 'milet & Aimer & 幾田りら'
CATALOG = 'VVXX01132B00Z'


def response_rows():
    # The three products from the captured packageResult and trackResult.
    packages, tracks = [], []
    for label, package, track, catalog, fmt, bits, rate in (
        ('43000087', 20089299, 20089303, CATALOG, 10, None, 44100),
        ('43000100', 20087847, 20087853, CATALOG+'_48', 12, '24', 48000),
        ('43000188', 30550348, 30550360, CATALOG, 15, '16', 44100),
    ):
        row = dict(packagePage=f'https://mora.jp/package/{label}/{catalog}/',
                   packageTitle=TITLE, artistName=ARTIST, packageId=catalog,
                   mediaFormatNo=fmt, bitPerSample=bits, samplingFreq=rate)
        packages.append(dict(row, materialNo=package, packageTrack=1, channelConf='2', distPartNo=catalog))
        tracks.append(dict(row, materialNo=track, packageNo=package, trackTitle=TITLE,
                           distPartNo=catalog+'-S01001', duration=188, trackNo=1))
    return packages, tracks


def local_row(*, material='20087853', dist=CATALOG+'_48-S01001', native=True, **kwargs):
    tags = [(MORA_MARKER, '10006001'), (MORA_TRACK, material), (MORA_PRODUCT, dist)] if native else []
    return dict(title=TITLE, codec='FLAC', bits=24, rate=48000, channels=2, duration=188,
                tags=json.dumps(tags)) | kwargs


def context(*rows):
    return dict(album=TITLE, artist=ARTIST, native=dict(catalogs=[CATALOG]), trackRows=list(rows))


def search(local, packages=None, tracks=None):
    defaults = response_rows()
    payload = dict(data=dict(packageResult=dict(list=defaults[0] if packages is None else packages),
                             trackResult=dict(list=defaults[1] if tracks is None else tracks)))
    with patch.object(mora, 'fetch_text', return_value=json.dumps(payload)) as fetch:
        hits = mora.search(TITLE, local=local)
        fetch.assert_called_once()
    return hits


def matches(hits):
    return [(h['url'], h['match']) for h in hits if 'match' in h]


class MoraCatalogTests(unittest.TestCase):
    def test_three_format_variants_and_catalog_identity(self):
        hits = search(context(local_row()))
        self.assertEqual([(h['codec'], h['bits'], h['rate'], h['bitrate']) for h in hits],
                         [('AAC-LC', None, 44100, 320000), ('FLAC', '24', 48000, None), ('FLAC', '16', 44100, None)])
        self.assertEqual([h['catalog'] for h in hits], [CATALOG, CATALOG+'_48', CATALOG])
        self.assertEqual(len({h['url'] for h in hits}), 3)
        self.assertEqual(matches(hits), [(hits[1]['url'], ProductMatch.EXACT.value)])
        self.assertNotIn('trackRows', hits[1])

    def test_aac_and_standard_flac_share_catalog_but_not_identity(self):
        for index, row in ((0, local_row(material='20089303', dist=CATALOG+'-S01001', codec='AAC', bits=0, rate=44100)),
                           (2, local_row(material='30550360', dist=CATALOG+'-S01001', bits=16, rate=44100))):
            hits = search(context(row))
            self.assertEqual(matches(hits), [(hits[index]['url'], ProductMatch.EXACT.value)])

    def test_best_guess_only_for_unique_compatible_product(self):
        row = local_row(native=False)
        hits = search(context(row))
        self.assertEqual(matches(hits), [(hits[1]['url'], ProductMatch.BEST_GUESS.value)])
        packages, tracks = response_rows()
        packages.append(dict(packages[1], packagePage='https://mora.jp/package/99/other/'))
        self.assertEqual(matches(search(context(row), packages, tracks)), [])
        self.assertEqual(matches(search(context(dict(row, rate=96000)))), [])
        self.assertEqual(matches(search(dict(context(row), artist='Different'))), [])
        self.assertEqual(matches(search(dict(context(row), album='Different'))), [])
        self.assertEqual(matches(search(context(row, row))), [])

    def test_missing_or_conflicting_native_evidence_never_exact(self):
        for row in (local_row(material='20089299'), local_row(material=''),
                    local_row(native=False), local_row(channels=1),
                    local_row(duration=200), local_row(bits=16),
                    local_row(tags=json.dumps([(MORA_MARKER, '10006001'), (MORA_MARKER, 'other'),
                                               (MORA_TRACK, '20087853'), (MORA_PRODUCT, CATALOG+'_48-S01001')]))):
            with self.subTest(row=row):
                self.assertNotIn(ProductMatch.EXACT.value, [v for _, v in matches(search(context(row)))])
        packages, tracks = response_rows()
        self.assertNotIn(ProductMatch.EXACT.value, [v for _, v in matches(search(context(local_row()), packages, []))])
        self.assertNotIn(ProductMatch.EXACT.value, [v for _, v in matches(search(context(local_row()), packages, tracks+[tracks[1]]))])
        # One pair cannot establish exact identity of a multi-track local group.
        self.assertNotIn(ProductMatch.EXACT.value, [v for _, v in matches(search(context(local_row(), local_row(material='20087854', dist='OTHER'))))])

    def test_multi_track_exact_requires_all_local_pairs_not_catalog_stems(self):
        packages, tracks = response_rows()
        package = dict(packages[1], packageTrack=2)
        first = tracks[1]
        # Numeric-only distPartNo occurs in the original mora files and must stay verbatim.
        second = dict(first, materialNo=12345678, distPartNo='14175001', trackTitle='Second', trackNo=2)
        row = local_row(material='12345678', dist='14175001', title='Second')
        hits = search(context(local_row(), row), [package], [first, second])
        self.assertEqual(hits[0]['match'], ProductMatch.EXACT.value)
        hits = search(context(local_row(), row), [package], [first])
        self.assertNotEqual(hits[0].get('match'), ProductMatch.EXACT.value)
        hits = search(context(local_row(), row), [package], [first, dict(second, distPartNo='14175000')])
        self.assertEqual(hits[0].get('match'), ProductMatch.EXACT.value)
        other = dict(package, packagePage='https://mora.jp/package/99/other/')
        hits = search(context(local_row(), row), [package, other], [first, second, *[dict(t, packagePage=other['packagePage']) for t in (first, second)]])
        self.assertEqual(matches(hits), [])

    def test_track_only_result_and_unknown_format(self):
        packages, tracks = response_rows()
        hits = search(context(local_row()), [], [tracks[1]])
        self.assertEqual(hits[0]['catalog'], CATALOG+'_48')  # packageId, not the track distPartNo.
        self.assertEqual(hits[0]['match'], ProductMatch.EXACT.value)
        unknown = dict(packages[1], mediaFormatNo=99)
        hits = search(context(local_row()), [unknown], [tracks[1]])
        self.assertIsNone(hits[0]['codec']); self.assertNotIn('match', hits[0])

    def test_material_identity_survives_catalog_and_title_changes(self):
        for row in (local_row(dist='DFXX00001B02A', title='Edited title'),
                    local_row(dist='', title='Edited title'),
                    local_row(tags=json.dumps([(MORA_MARKER, '10006001'), (MORA_TRACK, '20087853')]))):
            hits = search(context(row))
            self.assertEqual(matches(hits), [(hits[1]['url'], ProductMatch.EXACT.value)])
        packages, tracks = response_rows()
        track = dict(tracks[1], distPartNo=None, trackTitle='Renamed')
        hits = search(context(local_row()), packages, [track])
        self.assertEqual(matches(hits), [(hits[1]['url'], ProductMatch.EXACT.value)])
        # Multiple different distPartNo values must not disguise duplicate material IDs.
        self.assertEqual(matches(search(context(local_row()), packages, [track, dict(track, distPartNo='different')])), [])

    def test_search_catalog_fallback_preserves_package_identity(self):
        packages, tracks = response_rows()
        url = 'https://mora.jp/package/43000035/198704402883_F/'
        package = dict(packages[1], packagePage=url, packageId='198704402883_F', distPartNo=None)
        track = dict(tracks[1], packagePage=url, packageId='198704402883_F', distPartNo='track-only')
        self.assertEqual(search(None, [package], [track])[0]['catalog'], '198704402883_F')
        self.assertEqual(search(None, [], [track])[0]['catalog'], '198704402883_F')
        self.assertEqual(search(None, [dict(package, packageId=None)], [track])[0]['catalog'], '198704402883_F')
        self.assertEqual(search(None, [dict(package, distPartNo='package-catalog')], [track])[0]['catalog'], 'package-catalog')
        hit = search(None, [], [dict(track, packageId=None)])[0]
        self.assertEqual(hit['catalog'], '')
        self.assertIsNone(hit['tracks'])

    def test_search_canonicalizes_product_url_before_merging_evidence(self):
        packages, tracks = response_rows()
        tracks[1]['packagePage'] = tracks[1]['packagePage'].replace('mora.jp', 'www.mora.jp').rstrip('/')+'?foo=1'
        hits = search(context(local_row()), packages, tracks)
        self.assertEqual(len(hits), 3)
        self.assertEqual(hits[1]['match'], ProductMatch.EXACT.value)

    def test_preview_full_track_evidence_and_raw_payload(self):
        packages, tracks = response_rows()
        data = dict(packages[1], title=TITLE, cdPartNo=CATALOG,
                    trackList=[dict(tracks[1], title=TITLE)])
        raw = 'moraCallback('+json.dumps(data, ensure_ascii=False)+');'
        result = mora.candidate(packages[1]['packagePage'], context(local_row()), raw=raw)
        self.assertEqual(result['raw'], raw)
        self.assertEqual(result['catalog'], CATALOG+'_48')
        self.assertEqual(set(result['catalogs']), {'20087847', CATALOG, CATALOG+'_48'})
        self.assertEqual((result['matchedTracks'], result['localTracks']), (1, 1))
        self.assertEqual(result['match'], ProductMatch.EXACT.value)
        result = mora.candidate(packages[1]['packagePage'], context(local_row(dist='WRONG')), raw=raw)
        self.assertEqual(result['match'], ProductMatch.EXACT.value); self.assertEqual(result['matchedTracks'], 1)
        data.pop('distPartNo')
        result = mora.candidate(packages[1]['packagePage'], context(local_row()), raw='moraCallback('+json.dumps(data)+');')
        self.assertEqual(result['catalog'], '')

    def test_manager_search_uses_indexed_rows_without_saving_association(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)/'data'
            lib = Library(data_dir, data_dir/'config.json')
            with lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(lib.data.parent / 'fixture-root')))
            row = dict(local_row(), id='local', library_id='root', rel='local.flac', album_id='album',
                       album=TITLE, artist=ARTIST, albumartist=ARTIST, disc=1, track=1, available=1, search=TITLE)
            with lib.database.connect() as c:
                lib.indexer.index_track(c, row)
            service = manager_for(lib)
            request = dict(albumId='album', field='identifiers', provider='mora', keyword=TITLE)
            self.assertNotIn('trackRows', service.metadata_context(request))
            packages, tracks = response_rows()
            payload = dict(data=dict(packageResult=dict(list=packages), trackResult=dict(list=tracks)))
            with patch.object(mora, 'fetch_text', return_value=json.dumps(payload)) as fetch:
                hits = service.search_metadata(request)
                fetch.assert_called_once()
            self.assertEqual(hits[1]['match'], ProductMatch.EXACT.value)
            self.assertEqual(service.metadata_context(request)['links'], {})
            raw = 'moraCallback('+json.dumps(dict(packages[1], title=TITLE, trackList=[dict(tracks[1], title=TITLE)]))+');'
            with patch.object(mora, 'metadata', return_value=(mora.parse_metadata(raw),raw)) as fetch:
                first = service.fetch_metadata(dict(request, url=hits[1]['url']))
                again = service.fetch_metadata(dict(request, url=hits[1]['url']))
                fetch.assert_called_once()
            self.assertEqual(first['match'], ProductMatch.EXACT.value)
            self.assertEqual(again['match'], ProductMatch.EXACT.value)
            self.assertEqual(again['cacheOrigin'], 'cache')
            self.assertEqual(service.metadata_context(request)['links'], {})

    def test_exact_candidates_prevent_summary_fallback(self):
        packages, tracks = response_rows()
        with patch.object(mora, 'best_guess', side_effect=AssertionError('exact evidence must take precedence')):
            hits = search(context(local_row()), packages, tracks)
            self.assertEqual(matches(hits), [(hits[1]['url'], ProductMatch.EXACT.value)])
            duplicate = dict(packages[1], packagePage='https://mora.jp/package/99/other/')
            other = dict(tracks[1], packagePage=duplicate['packagePage'])
            hits = search(context(local_row()), packages+[duplicate], tracks+[other])
            self.assertEqual(matches(hits), [])
