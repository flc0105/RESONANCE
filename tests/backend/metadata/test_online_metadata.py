import copy
import json
import unittest
from unittest.mock import patch
from backend.extensions.catalog.apple import AppleMetadata
from backend.extensions.catalog.identifiers import apple_album_id
from backend.extensions.catalog.metadata import OnlineMetadata

URL='https://music.apple.com/jp/album/test/123'

def song(aid):
    return {'id':str(aid),'type':'songs','attributes':{'name':f'Song {aid}','releaseDate':'2020-01-01'}}


def album(next_page=None):
    rel={'data':[song(1),song(2)] if not next_page else [song(1)]}
    if next_page: rel['next']=next_page
    return {'id':'123','type':'albums','attributes':{'name':'Test','artistName':'Artist','url':URL,'releaseDate':'2020-01-01','trackCount':2,'upc':'0123456789'},'relationships':{'tracks':rel}}

class OnlineMetadataTests(unittest.TestCase):
    def test_apple_jp_only(self):
        self.assertEqual(apple_album_id('123'),'123');self.assertEqual(apple_album_id(URL+'?i=1'),'123')
        for url in ('https://music.apple.com/us/album/test/123','https://music.apple.com.evil.test/jp/album/test/123','https://foo@music.apple.com/jp/album/test/123','http://music.apple.com/jp/album/test/123','https://music.apple.com/jp/artist/test/123'):
            with self.assertRaises(ValueError):apple_album_id(url)

    def test_search_jp_catalog(self):
        service=OnlineMetadata();a=album();invalid=copy.deepcopy(a);invalid['attributes']['url']='https://evil.test/jp/album/test/123'
        with patch.object(service.adapter('apple').client,'catalog',return_value={'results':{'albums':{'data':[invalid,a,a]}}}) as request:
            hits=service.search({'provider':'apple','keyword':'A & B'})
        self.assertEqual(len(hits),1);self.assertEqual(hits[0]['url'],URL);self.assertEqual(hits[0]['date'],'2020-01-01')
        self.assertEqual(request.call_args.args[0],'jp');self.assertIn('types=albums',request.call_args.args[1]);self.assertIn('term=A+%26+B',request.call_args.args[1])

    def test_apple_complete_metadata_and_raw_download(self):
        service=AppleMetadata();a=album('/v1/catalog/jp/albums/123/tracks?offset=1');data={'data':[a]}
        with patch.object(service.client,'catalog',side_effect=[data,{'data':[song(2)]}]) as request:
            result=service.candidate(URL)
        self.assertEqual(result['filename'],'123.json');self.assertEqual(result['format'],'json');self.assertEqual(result['trackTitles'],['Song 1','Song 2'])
        exported=json.loads(result['raw']);self.assertEqual(exported['data'][0]['attributes']['upc'],'0123456789');self.assertEqual(exported['data'][0]['relationships']['tracks'],{'data':[song(1),song(2)]})
        self.assertEqual(request.call_args_list[1].args[1],'albums/123/tracks?offset=1&include%5Bsongs%5D=credits&l=ja')

    def test_reject_bad_pagination_but_accept_partial_results(self):
        service=AppleMetadata()
        for next_page in ('https://evil.test/v1/catalog/jp/albums/123/tracks?offset=1','/v1/catalog/us/albums/123/tracks?offset=1','/v1/catalog/jp/albums/456/tracks?offset=1'):
            with patch.object(service.client,'catalog',return_value={'data':[album(next_page)]}) as request:
                with self.assertRaises(ValueError):service.candidate('123')
                self.assertEqual(request.call_count,1)
        a=album();a['attributes']['trackCount']=5
        with patch.object(service.client,'catalog',return_value={'data':[a]}) as request:
            result=service.candidate('123')
            self.assertEqual(result['tracks'],5);self.assertEqual(result['trackTitles'],['Song 1','Song 2'])
            self.assertEqual(request.call_count,1);self.assertEqual(request.call_args.args[0],'jp')
            self.assertEqual(json.loads(result['raw']),{'data':[a]})
        next_page='/v1/catalog/jp/albums/123/tracks?offset=1'
        with patch.object(service.client,'catalog',side_effect=[{'data':[album(next_page)]},{'data':[song(2)],'next':next_page}]):
            with self.assertRaises(ValueError):service.candidate('123')

    def test_partial_apple_rows_and_empty_response_project_available_fields(self):
        from backend.extensions.catalog.track_credits import match
        from backend.extensions.catalog.results import FieldStatus
        import tempfile
        a=album();a['attributes']['editorialNotes']={'standard':'Album intro'}
        s=song(2);s['attributes'].update(discNumber=1,trackNumber=2,durationInMillis=100000,composerName='Composer')
        video={'id':'mv','type':'music-videos','attributes':{'name':'Song 1','discNumber':1,'trackNumber':1,'durationInMillis':100000,'composerName':'Do not use'}}
        a['relationships']['tracks']['data']=[video,s]
        def row(i):
            return dict(id=str(i),title=f'Song {i}',disc=1,track=i,duration=100,source='mora',tags='[]')
        with tempfile.TemporaryDirectory() as d:
            from pathlib import Path
            from backend.library.service import Library
            Library(Path(d),Path(d)/'config.json')
            service=OnlineMetadata(Path(d))
            with patch.object(service.adapter('apple').client,'catalog',return_value={'data':[a]}) as request:
                result=service.candidate({'provider':'apple','url':'123','field':'description'},None)
                cached=service.candidate({'provider':'apple','url':'123','field':'description'},None,cache_only=True)
                self.assertEqual(request.call_count,2)
            self.assertEqual(result['meta']['description'],'Album intro')
            self.assertEqual(result['tracks'],2);self.assertEqual(result['trackTitles'],['Song 2'])
            self.assertEqual(cached['cacheOrigin'],'cache')
            self.assertEqual(json.loads(result['raw'])['data'][0]['relationships']['tracks']['data'],[video,s])
            rows=match('apple',result,[row(1),row(2)],field='composer')
            self.assertFalse(rows[0]['matched']);self.assertEqual(rows[0]['composer'],[])
            self.assertEqual(rows[0]['fieldResult'].status,FieldStatus.UNAVAILABLE)
            self.assertTrue(rows[1]['matched']);self.assertEqual(rows[1]['composer'],['Composer'])
            a['relationships']['tracks']['data']=[]
            with patch.object(service.adapter('apple').client,'catalog',return_value={'data':[a]}) as request:
                result=service.candidate({'provider':'apple','url':'123','field':'description','refresh':True},None)
                self.assertEqual(request.call_count,2)
                self.assertEqual(result['meta']['description'],'Album intro')
                self.assertEqual(result['tracks'],2);self.assertEqual(result['trackTitles'],[])
                self.assertTrue(all(not r['matched'] for r in match('apple',result,[row(1),row(2)])))
