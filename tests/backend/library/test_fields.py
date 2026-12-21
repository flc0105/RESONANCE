import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from backend.library.fields.contract import RULES, read_rules
from backend.library.fields.projection import track_details
from backend.library.fields.values import Album, Track, MISSING
from backend.library.sources import MORA_ISRC


def saved(**meta):
    return {'meta': meta, 'sources': {key: 'custom' for key in meta}}


def row(tags=(), **facts):
    return dict({'tags': json.dumps(tags), 'codec': 'FLAC', 'date': ''}, **facts)


class LibraryFieldsTests(TestCase):
    def test_raw_values_do_not_take_part_in_name_splitting_or_aliasing(self):
        pairs = [['CoMpOsEr', ' A & B '], ['COMPOSER', ' A & B '], ['composer', 'C/D']]
        track = Track(row(pairs), saved(composer=['Outer'], credits={'Composer': ['Credit']}))
        self.assertEqual(track.get('track.effective.composer'), ['Credit'])
        self.assertEqual(track.get('track.saved.composer'), ['Outer'])
        self.assertEqual(track.get('track.tag.COMPOSER'), [' A & B ', ' A & B ', 'C/D'])
        self.assertEqual(track.get('track.raw_tags'), pairs)
        result = track.resolve('track.effective.composer')
        self.assertEqual((result.origin, result.source), ('track.saved.credits.Composer', 'custom'))
        for protected, expected in [((), ['A', 'B']), (('A & B',), ['A & B'])]:
            track = Track(row(pairs[:1]), saved(composer=['Outer']), protected=protected)
            self.assertEqual(track.get('track.effective.composer'), expected)
            self.assertEqual(track.get('track.tag.composer'), [' A & B '])
        self.assertIs(Track(row(), saved(composer=['Outer'])).resolve('track.effective.composer'), MISSING)

    def test_metadata_info_and_playback_use_same_effective_values(self):
        tags = [['COMPOSER','Original'], ['GENRE','Rock'], ['ISRC','USABC2512345'], ['DATE','2019']]
        meta = saved(credits={'Composer': ['Credit']}, composer=['Outer'], genre=['Pop'],
                     isrc=['JPABC2512345'], release_date=['2020-04-02'])
        track = Track(row(tags), meta, Album(saved(genre=['Classical']), []))
        result = track_details(track)
        info = {r['key']: r['value'] for r in result['metadata_info']}
        self.assertEqual(info['composer'], ['Credit'])
        self.assertEqual(info['composer'], result['credits']['composer'])
        self.assertEqual(info['genre'], ['Pop'])
        self.assertEqual(info['isrc'], ['JPABC2512345'])
        self.assertEqual(info['release_date'], ['2020-04-02'])
        self.assertEqual(result['original_date'], '2019')
        self.assertEqual(track.get('track.effective.release_year'), 2020)
        self.assertEqual(track.get('track.saved.release_date'), ['2020-04-02'])
        self.assertEqual(track.get('track.saved.composer'), ['Outer'])

    def test_record_label_credit_keeps_the_resolved_album_origin(self):
        evidence = row([['LABEL', 'Tag label']])
        for meta, rows, labels, origin in [
            (saved(record_label='Universal Music LLC'), [evidence], ['Universal Music LLC'], 'album.saved.record_label'),
            (saved(), [evidence], ['Tag label'], 'album.tracks.label'),
            (saved(), [row([['ORGANIZATION', 'Company']])], ['Company'], 'album.tracks.organization'),
            (saved(), [], [], ''),
        ]:
            with self.subTest(origin=origin):
                detail = track_details(Track(row(), saved(), Album(meta, rows)))
                self.assertEqual(detail['credits']['record_label'], labels)
                self.assertEqual(detail['record_label_origin'], origin)

    def test_genre_isrc_precedence_and_explicit_empty(self):
        evidence = row([['GENRE','Jazz'],['ISRC','us-abc-25-12345']])
        album = Album(saved(genre=['Pop']), [evidence])
        track = Track(evidence, saved(), album)
        self.assertEqual(track.get('track.effective.genre'), ['Jazz'])
        self.assertEqual(track.get('track.effective.isrc'), ['USABC2512345'])
        self.assertEqual(track.get('track.tag.isrc'), ['us-abc-25-12345'])
        self.assertEqual(Track(row(), saved(), album).get('track.effective.genre'), ['Pop'])
        empty = Track(evidence, saved(genre=[], isrc=[]), album)
        for key in ('genre', 'isrc'):
            self.assertEqual(empty.get('track.effective.' + key), [])
        sibling = Album(saved(), [row(), evidence, row([['GENRE','JAZZ'],['GENRE','Soul']])])
        self.assertEqual(Track(row(), saved(), sibling).get('track.effective.genre'), ['Jazz','Soul'])
        mora = Track(row([[MORA_ISRC,'JPABC2512345'],['ISRC','USABC2512345']]), saved())
        self.assertEqual(mora.get('track.effective.isrc'), ['JPABC2512345'])
        self.assertEqual(mora.get('track.tag.isrc'), ['USABC2512345'])

    def test_track_date_aliases_and_precision(self):
        for tags, expected in [
            ([['YEAR','2020'],['dAtE','2024-03-15']], '2024-03-15'),
            ([['DATE',''],['DATE','2024年3月15日']], '2024-03-15'),
            ([['DATE','Unknown'],['RELEASEDATE','2022-09-30'],['YEAR','2020']], '2022-09-30'),
            ([['DATE','0000'],['YEAR','2019']], '2019'),
            ([['ORIGINALDATE','2018-01-03']], '2018-01-03'),
            ([['ORIGINALYEAR','2017']], '2017'), ([['©day','2021-02-05']], '2021-02-05'),
            ([['TDRL','2016-08']], '2016-08'), ([['TDOR','2015']], '2015'),
            ([['release_date','2014/01/02']], '2014-01-02'),
            ([['DATE','2023-02-29']], None), ([['DATE','unknown']], None),
        ]:
            with self.subTest(tags=tags):
                track = Track(row(tags), saved(), Album(saved(release_date='2010-01-01'), []))
                self.assertEqual(track.get('track.effective.release_date'), expected)
                self.assertEqual(track.get('track.effective.release_year'), int(expected[:4]) if expected else None)
                self.assertEqual(track.get('track.raw_tags'), tags)
                self.assertIsNone(track_details(track)['original_date'])
        self.assertEqual(Track(row(date='2013-10-02'), saved()).get('track.effective.release_date'), '2013-10-02')
        self.assertIsNone(Track(row(date='2013'), saved(release_date=[])).get('track.effective.release_year'))

    def test_typed_library_facts_are_independent_of_saved_metadata(self):
        track = Track(row(bits=24, rate=44100, library_id='lib', rel='Album (2019)/track.flac',
                          source='Unknown'), saved())
        self.assertEqual(track.get('track.audio.spec'), (24, 44100))
        self.assertEqual(track.get('track.source'), 'Unknown')
        self.assertEqual(track.get('track.library_id'), 'lib')
        self.assertEqual(track.get('track.file.relative_path'), 'Album (2019)/track.flac')
        self.assertIsNone(track.get('track.effective.release_year'))
        self.assertIsNone(Track(row(bits=0, rate=44100), saved()).get('track.audio.spec'))
        with self.assertRaises(KeyError):
            track.get('track.effective.unknown')

    def test_invalid_contracts_are_rejected(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'test.json'
            for chain in ([], ['track.saved.composer'], ['track.tag.composer']*2, ['album.effective.genre']):
                path.write_text(json.dumps({**RULES, 'track.effective.composer': chain}))
                with self.assertRaises(ValueError):
                    read_rules(path)

    def test_file_facts_and_credit_paths(self):
        track=Track(row(rel='A/B/Song.FLAC',mtime=123,added_at=456,source='Qobuz'),
                    saved(credits={'Composer':['A'],'Lyrics':['B'],'Vocals':['C'],'Mixing Engineer':['D']}))
        for path,expected in [('track.file.name','Song.FLAC'),('track.file.directory','A/B'),
                              ('track.file.extension','flac'),('track.file.modified_at',123),
                              ('track.added_at',456),('track.source_id','qobuz'),
                              ('track.saved.credits.Composer',['A']),('track.saved.credits.Lyrics',['B']),
                              ('track.saved.credits.Vocals',['C']),('track.saved.credits["Mixing Engineer"]',['D'])]:
            self.assertEqual(track.get(path),expected)
