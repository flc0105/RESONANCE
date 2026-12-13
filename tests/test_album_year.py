import json
import tempfile
import unittest
from pathlib import Path
from backend.library.service import Library
from backend.library.queries import album_year_key


class AlbumYearTests(unittest.TestCase):
    def test_priority_and_directory_fallback(self):
        cases = [
            ([['YEAR','2014'],['DATE','2015-01-01']], '2015-01-01', 'A (2016)/01.flac', '2014'),
            ([['dAtE','2015-07-01']], '', 'A (2016)/01.flac', '2015'),
            ([['YEAR',''],['YEAR','2012'],['DATE','2015']], '2015', 'A (2016)/01.flac', '2012'),
            ([['DATE','unknown'],['ORIGINALDATE','2010']], 'unknown', 'A (2016)/01.flac', '2010'),
            ([['©day','2020-03-15']], '', 'A (2016)/01.m4a', '2020'),
            ([], '2018-12-31', 'A (2016)/01.flac', '2018'),
            ([['YEAR','unknown']], '', 'A (2016)/Disc 1/01.flac', '2016'),
            ([], '', 'Outer (2014)/Inner (2016)/01.flac', '2016'),
            ([], '', 'A/01 (2017).flac', ''),
            ([], '', 'A (2016 Remaster)/01.flac', ''),
            ([], '', 'A/01.flac', ''),
        ]
        for tags, date, rel, expected in cases:
            with self.subTest(tags=tags,rel=rel):
                self.assertEqual((album_year_key(json.dumps(tags),date,rel) or '')[1:],expected)

    def test_existing_index_album_year_consistency(self):
        with tempfile.TemporaryDirectory() as work:
            base=Path(work); lib=Library(base/'data',base/'config.json')
            rows=[('a','root','Album (2014)/01.flac','A','Album','Artist','','release','first',json.dumps([])),
                  ('b','root','Album (2014)/02.flac','B','Album','Artist','','release','second',json.dumps([['YEAR','2015']])),
                  ('c','root','Other (2016)/01.flac','C','Other','Artist','','other','third',json.dumps([]))]
            with lib.database.connect() as c:
                c.executemany('INSERT INTO tracks(id,root,rel,title,album,albumartist,date,album_id,search,tags) VALUES (?,?,?,?,?,?,?,?,?,?)',rows)
            self.assertEqual(lib.queries.albums(q='first')['items'][0]['year'],'2015')
            self.assertEqual(lib.queries.tracks(album='release',limit=1)['year'],'2015')
            self.assertEqual(lib.queries.tracks(album='release',favorite=True)['year'],'2015')
            self.assertEqual(lib.queries.tracks(album='other')['year'],'2016')
            self.assertEqual(lib.queries.albums()['items'][0]['date'],'')
            self.assertEqual(lib.queries.track('a',True)['tags'],[])
            self.assertEqual(lib.queries.track('b',True)['tags'],[['YEAR','2015']])
            self.assertEqual(lib.queries.track('a')['album_id'],'release')
            self.assertNotIn('year',lib.queries.tracks())

    def test_album_sorting_across_pages_and_search(self):
        with tempfile.TemporaryDirectory() as work:
            lib=Library(Path(work)/'data',Path(work)/'config.json')
            rows=[('a','a','Alpha','Zulu',10,1,'match'),('b','b','Zulu','Alpha',20,1,'match'),
                  ('c','c','Beta','Beta',30,1,'match'),('aa','a','Alpha','Zulu',40,1,'other'),
                  ('gone','b','Zulu','Alpha',999,0,'other')]
            with lib.database.connect() as c:
                c.executemany('INSERT INTO tracks(id,album_id,album,albumartist,added_at,available,search,root,rel) VALUES (?,?,?,?,?,?,?,\'root\',?)', [(*r,r[0]+'.flac') for r in rows])
            ids=lambda **kw:[r['id'] for r in lib.queries.albums(**kw)['items']]
            self.assertEqual(ids(),['b','c','a'])
            self.assertEqual(ids(sort='album'),['a','c','b'])
            self.assertEqual(ids(sort='recent'),['a','c','b'])
            self.assertEqual(ids(q='match',sort='recent',limit=1,offset=1),['c'])
            self.assertEqual(ids(q='match',sort='recent'),['a','c','b'])
            with self.assertRaises(ValueError): lib.queries.albums(sort='invalid')

if __name__ == '__main__': unittest.main()
