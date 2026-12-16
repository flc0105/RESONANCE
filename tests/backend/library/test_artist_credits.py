import json
import tempfile
import unittest
from pathlib import Path
from backend.library.service import Library

class ArtistCreditsTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        base=Path(tmp.name);music=base/'music';music.mkdir()
        self.lib=Library(base/'data',base/'config.json')
        self.lib.settings.set_config({'libraries':[{'path':str(music)}], 'artist_rules':{'separators':['、',' & '], 'protected_names':['MYTH & ROID'], 'aliases':{'Jay Chou':'周杰伦'}}})
        self.root=self.lib.settings.enabled_libraries()[0]['id']

    def add(self,tid,artists,primary=None,available=1):
        tags=[['ARTIST',v] for v in artists]+[['ALBUMARTIST',v] for v in (primary or [])]
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c,dict(id=tid,library_id=self.root, rel=tid+'.flac',artist=' / '.join(artists),albumartist=primary[0] if primary else ' / '.join(artists),tags=json.dumps(tags),album_id=tid,album=tid,title=tid,available=available))

    def test_visible_credits_and_existing_routes(self):
        self.add('one',['Jay Chou、 Aimer','MYTH & ROID','A / B'],['Aimer & MYTH & ROID','Hidden'])
        track=self.lib.tracks.track('one')
        identities={a['name']:a['id'] for a in self.lib.artist_queries.facets('artist','all')}
        for field,names in [('artist',['周杰伦','Aimer','MYTH & ROID','A / B']),('albumartist',['Aimer','MYTH & ROID'])]:
            links=track[field+'_links']
            self.assertEqual(''.join(p['text'] for p in links),track[field])
            self.assertEqual([p['id'] for p in links if 'id' in p],[identities[name] for name in names])
            for p in links:
                if 'id' in p:self.assertEqual(self.lib.artist_queries.artist_detail(p['id'])['artist']['id'],p['id'])
        self.lib.favorites.favorite('one',True)
        playlist=self.lib.playlists.create_playlist('Test');self.lib.playlists.add_items(playlist['id'],['one'])
        for item in [self.lib.tracks.tracks()['items'][0],self.lib.tracks.tracks(favorite=True)['items'][0],self.lib.playlists.get(playlist['id'])['items'][0],self.lib.artist_queries.artist_detail(identities['Aimer'])['favorites'][0]]:
            self.assertEqual(item['artist_links'],track['artist_links'])
        self.assertEqual(self.lib.albums.albums()['items'][0]['albumartist_links'],track['albumartist_links'])
        self.assertEqual(self.lib.tracks.artist_credits(['one','missing','one']),[{'id':'one','album_id':track['album_id'],'artist_links':track['artist_links'],'albumartist_links':track['albumartist_links']}])

    def test_literal_and_multivalue_same_display(self):
        self.add('one',['A / B']);self.add('two',['A','B'])
        a,b=(self.lib.tracks.track(id) for id in ['one','two'])
        self.assertEqual(a['artist'],b['artist'])
        self.assertEqual(len(a['artist_links']),1)
        self.assertEqual(len(b['artist_links']),3)
        self.assertNotEqual(a['artist_links'][0]['id'],b['artist_links'][0]['id'])

    def test_unavailable_and_rule_rebuild(self):
        self.add('one',['Jay Chou']);self.add('two',['Other']);self.add('missing',['Gone'],available=0)
        old=self.lib.tracks.artist_credits(['one'])[0]['artist_links'][0]['id']
        other=self.lib.tracks.track('two')['artist_links'][0]['id']
        self.lib.settings.set_config(dict(self.lib.settings.config(),artist_rules={'aliases':{'Jay Chou':'Other'}}))
        self.assertNotEqual(old,other)
        self.assertEqual(self.lib.tracks.artist_credits(['one'])[0]['artist_links'],[{'text':'Jay Chou','id':other}])
        self.assertEqual(self.lib.tracks.artist_credits(['missing'])[0]['artist_links'],[])
        for ids in [[],[1],['']*501,['x'*129],None]:
            with self.assertRaises(ValueError):self.lib.tracks.artist_credits(ids)
