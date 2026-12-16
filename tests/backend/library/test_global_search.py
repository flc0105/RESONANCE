import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.library.service import Library
from backend.core.text import norm


class GlobalSearchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        roots = [base / 'music', base / 'cd']
        for root in roots: root.mkdir()
        self.lib = Library(base/'data', base/'config.json')
        self.lib.settings.set_config({'libraries':[{'path':str(p)} for p in roots], 'artist_rules':{
            'aliases':{'Jay Chou':'周杰伦','周杰倫':'周杰伦'}, 'separators':[' & '], 'protected_names':['MYTH & ROID']}})
        self.roots = [r['id'] for r in self.lib.settings.enabled_libraries()]

    def add(self, tid, title, artist, album, primary=None, aid=None, root=0, available=1, rel=None, date='2020', source='Qobuz'):
        primary = primary or artist; aid = aid or album; rel = rel or tid+'.flac'
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c, dict(id=tid, library_id=self.roots[root], rel=rel, title=title, artist=artist,
                albumartist=primary, album=album, album_id=aid, available=available, source=source,
                tags=json.dumps([['ARTIST',artist],['ALBUMARTIST',primary]]), date=date, duration=120,
                search=norm(' '.join([title,artist,album,primary,date,rel,source]))))

    def page(self, q, kind, **kwargs): return self.lib.discovery.global_search(q, kind, **kwargs)
    def ids(self, q, kind, **kwargs): return [r['id'] for r in self.page(q,kind,**kwargs)['items']]

    def test_artist_identity_alias_guest_protected_and_unavailable(self):
        self.add('a','Song','Jay Chou','One')
        self.add('b','Other','周杰伦','One','周杰伦')
        self.add('c','Guest Song','MYTH & ROID & Guest','One','周杰倫')
        self.add('d','Missing','Guest','Lost',available=0)
        for q in ['周杰伦','周杰倫',' jay CHOU ']:
            result=self.lib.discovery.global_search(q)
            self.assertEqual([x['name'] for x in result['artists']['items']],['周杰伦'])
            self.assertEqual(result['artists']['items'][0]['count'],3)
            self.assertEqual(result['albums']['items'][0]['count'],3)
            self.assertEqual({x['id'] for x in result['tracks']['items']},{'a','b','c'})
        self.assertEqual(self.page('Guest','artists')['items'][0]['count'],1)
        self.assertEqual(self.ids('Guest','albums'),[])
        self.assertEqual(self.ids('Guest','tracks'),['c'])
        self.assertEqual(self.page('MYTH & ROID','artists')['items'][0]['name'],'MYTH & ROID')
        self.assertEqual(self.page('Missing','tracks')['total'],0)
        # Old ordinary artist discovery retains its primary scope.
        self.assertEqual(self.lib.artist_queries.facets('artist',q='Guest'),[])

    def test_album_title_not_track_title_and_complete_aggregation(self):
        self.add('a','Hit','A','Sun Dance',aid='q')
        self.add('b','Other','Guest','Sun Dance','A',aid='q')
        self.add('c','Hit','A','Sun Dance',aid='cd',root=1,source='CD')
        self.add('d','Gone','A','Sun Dance',aid='q',available=0)
        self.assertEqual(self.ids('Hit','albums'),[])
        self.assertEqual(self.ids('Hit','tracks'),['a','c'])
        page=self.page('Sun Dance','albums')
        self.assertEqual(page['total'],2)
        self.assertEqual({x['id']:(x['count'],x['duration']) for x in page['items']},{'q':(2,240),'cd':(1,120)})
        self.assertEqual({x['source'] for x in page['items']},{'Qobuz','CD'})
        self.assertTrue(all(x['albumartist_links'] for x in page['items']))
        self.assertEqual(self.lib.albums.albums(q='Hit')['total'],2)

    def test_title_rank_and_fallback_fields_literal_normalization(self):
        self.add('exact','Café','Z','Z')
        self.add('prefix','Cafe\u0301 Live','Y','Y')
        self.add('contains','Le Café','X','X')
        self.add('related','Other','Café','W')
        self.add('path','Other','A','A',rel='Café/Track.flac')
        self.add('literal','100%_\\','T','T')
        self.assertEqual(self.ids('CAFE\u0301','tracks'),['exact','prefix','contains','related','path'])
        for q in ('%','_','\\'): self.assertEqual(self.ids(q,'tracks'),['literal'])
        self.assertEqual(self.page('2020','tracks')['total'],6)
        self.assertEqual(self.page('Qobuz','tracks')['total'],6)
        self.assertEqual(self.page('2020','albums')['total'],0)
        self.assertEqual(self.page('does-not-exist','tracks')['total'],0)

    def test_real_totals_stable_pages_preview_and_bounded_artist_decoration(self):
        for i in range(15): self.add(f't{i:02}',f'Music {i:02}',f'Music {i:02}',f'Music {i:02}')
        with patch.object(self.lib.artist_artwork,'decorate',wraps=self.lib.artist_artwork.decorate) as decorate:
            overview=self.lib.discovery.global_search('music')
            self.assertEqual(len(decorate.call_args.args[0]),6)
        for kind,cap in [('artists',6),('albums',6),('tracks',10)]:
            self.assertEqual(overview[kind]['total'],15)
            self.assertEqual(len(overview[kind]['items']),cap)
            full=self.ids('music',kind)
            paged=[]
            for offset in range(0,15,4):
                page=self.page('music',kind,limit=4,offset=offset)
                self.assertEqual(page['total'],15); paged.extend(x['id'] for x in page['items'])
            self.assertEqual(paged,full); self.assertEqual(len(set(paged)),15)
            self.assertEqual(self.page('music',kind,offset=99),{'items':[],'total':15})
        self.lib.favorites.favorite('t00',True)
        self.assertEqual(self.page('music','tracks')['total'],15)
        self.assertEqual(self.lib.tracks.tracks(favorite=True)['total'],1)

    def test_scoped_alias_search_preserves_filters_and_existing_metadata(self):
        self.add('a','Song','周杰伦','One',aid='one')
        self.add('b','Other','Jay Chou','One',aid='one')
        self.add('c','Guest song','Guest','Two',primary='周杰伦',aid='two')
        self.add('d','Unrelated','Other','Three',aid='three',root=1)
        self.add('gone','Gone','周杰伦','Gone',available=0)
        self.lib.favorites.favorite('a',True)
        self.lib.favorites.favorite('gone',True)
        for q in ['jay chou','JAY CHOU','周杰倫',' jay CHOU ']:
            self.assertEqual([r['name'] for r in self.lib.artist_queries.facets('artist',q=q)],['周杰伦'])
            self.assertEqual({r['id'] for r in self.lib.albums.albums(q=q)['items']},{'one','two'})
            self.assertEqual({r['id'] for r in self.lib.tracks.tracks(q=q)['items']},{'a','b','c'})
            self.assertEqual({r['id'] for r in self.lib.tracks.tracks(q=q,favorite=True)['items']},{'a','gone'})
            self.assertEqual(self.lib.tracks.tracks(q=q,library_id=self.roots[1])['total'],0)
            self.assertEqual(self.lib.tracks.tracks(q=q,limit=1,offset=1)['total'],3)
            self.assertEqual({r['id'] for r in self.lib.tracks.random_tracks({'q':q},[],[],10)['items']},{'a','b','c'})
        identity=self.lib.artist_queries.facets('artist',q='Jay Chou')[0]['id']
        self.assertEqual(self.lib.artist_queries.facets('artist',q='Jay Chou',pinned=True),[])
        self.lib.artists.set_pin(identity,True)
        self.assertEqual(self.lib.artist_queries.facets('artist',q='Jay Chou',pinned=True)[0]['id'],identity)
        self.assertEqual(self.lib.tracks.tracks(q='Guest song')['items'][0]['id'],'c')
        self.assertEqual(self.lib.albums.albums(q='Guest song')['items'][0]['id'],'two')
        self.assertEqual(self.lib.tracks.tracks(q='2020')['total'],4)
        self.assertEqual(self.lib.tracks.tracks(q='%')['total'],0)
        self.assertEqual(self.lib.tracks.tracks(q='_')['total'],0)

    def test_alias_editor_persists_and_rejects_conflicts_without_rewriting_tracks(self):
        self.add('a','Song','周杰伦','One')
        self.add('b','Other','Other artist','Two')
        cfg=self.lib.settings.config();cfg['artist_rules']['aliases']['OtherAlias']='Other artist'
        cfg['artist_rules']['aliases']['Future Alias']='Dormant Name'
        self.lib.settings.set_config(cfg)
        identity=self.lib.artist_queries.facets('artist',q='周杰伦')[0]['id']
        self.assertEqual(set(self.lib.artist_queries.artist_detail(identity)['artist']['aliases']),{'Jay Chou','周杰倫'})
        with self.lib.database.connect() as c: before=[tuple(r) for r in c.execute('SELECT * FROM tracks ORDER BY id')]
        for bad in [['OtherAlias'],['otheralias'],['Dormant Name'],['周杰伦'],[''],[12],None]:
            with self.subTest(bad=bad),self.assertRaises(ValueError): self.lib.settings.set_artist_aliases(identity,bad)
        self.assertEqual(self.lib.settings.set_artist_aliases(identity,['other artist'])['merge_required'],['Other artist'])
        self.assertEqual(self.lib.settings.config(),cfg)
        result=self.lib.settings.set_artist_aliases(identity,['Jay Chou','J Chou',' J Chou '])
        self.assertEqual(result,{'aliases':['Jay Chou','J Chou'],'active':True})
        self.assertEqual(self.lib.tracks.tracks(q='j chou')['total'],1)
        self.assertEqual(self.lib.albums.albums(q='j chou')['total'],1)
        self.assertEqual(self.lib.discovery.global_search('j chou','artists')['total'],1)
        self.assertEqual(self.lib.tracks.tracks(q='周杰倫')['total'],0)
        self.assertEqual(self.lib.settings.config()['artist_rules']['aliases'],{'Jay Chou':'周杰伦','J Chou':'周杰伦','OtherAlias':'Other artist','Future Alias':'Dormant Name'})
        self.assertEqual(self.lib.settings.config()['artist_rules']['protected_names'],cfg['artist_rules']['protected_names'])
        self.assertEqual(self.lib.settings.config()['libraries'],cfg['libraries'])
        with self.lib.database.connect() as c: self.assertEqual([tuple(r) for r in c.execute('SELECT * FROM tracks ORDER BY id')],before)
        self.lib.lock.acquire()
        try:
            with self.assertRaises(ValueError): self.lib.settings.set_artist_aliases(identity,[])
        finally: self.lib.lock.release()
        reopened=Library(self.lib.data,self.lib.settings.config_file)
        self.assertEqual(reopened.artist_queries.artist_detail(identity)['artist']['aliases'],['Jay Chou','J Chou'])
        reopened.settings.set_artist_aliases(identity,[])
        self.assertEqual(reopened.discovery.global_search('j chou','tracks')['total'],0)

    def test_alias_editor_confirms_existing_artist_merge(self):
        self.add('a','Song','鎖那','One')
        self.add('b','Other','sana','Two')
        self.add('c','Guest','Third','Three')
        identity=self.lib.artist_queries.facets('artist',q='鎖那')[0]['id']
        source=self.lib.artist_queries.facets('artist',q='sana')[0]['id']
        self.lib.artists.set_pin(source,True)
        self.lib.favorites.favorite('b',True)
        cfg=self.lib.settings.config()
        with self.lib.database.connect() as c: before=[tuple(r) for r in c.execute('SELECT * FROM tracks ORDER BY id')]
        self.assertEqual(self.lib.artist_queries.artist_detail(identity)['artist']['aliases'],[])
        preview=self.lib.settings.set_artist_aliases(identity,['sana','锁那']);self.assertEqual(preview['merge_required'],['sana'])
        self.assertEqual(self.lib.settings.config(),cfg)
        self.assertEqual(self.lib.artist_queries.facets('artist',q='sana')[0]['id'],source)
        self.assertEqual(self.lib.settings.set_artist_aliases(identity,['sana','锁那','Third'],{'signature':preview['merge_plan']['signature']})['merge_required'],['sana','Third'])
        self.assertEqual(self.lib.settings.config(),cfg)
        self.assertEqual(self.lib.settings.set_artist_aliases(identity,['sana','锁那'],{'signature':preview['merge_plan']['signature']}),{'aliases':['sana','锁那'],'active':True})
        for q in ('sana','SANA','锁那','鎖那'):
            self.assertEqual(self.lib.artist_queries.facets('artist',q=q)[0]['id'],identity)
            self.assertEqual(self.lib.discovery.global_search(q,'artists')['total'],1)
            self.assertEqual(self.lib.albums.albums(q=q)['total'],2)
            self.assertEqual(self.lib.tracks.tracks(q=q)['total'],2)
            self.assertEqual(self.lib.tracks.tracks(q=q,favorite=True)['total'],1)
        self.assertTrue(self.lib.artist_queries.artist_detail(identity)['artist']['pinned'])
        with self.lib.database.connect() as c: self.assertEqual([tuple(r) for r in c.execute('SELECT * FROM tracks ORDER BY id')],before)
        self.assertEqual(self.lib.settings.set_artist_aliases(identity,['sana','锁那']),{'aliases':['sana','锁那'],'active':True})
        self.lib.settings.set_artist_aliases(identity,['锁那'])
        self.assertEqual(self.lib.artist_queries.facets('artist',q='sana')[0]['id'],source)

    def test_alias_merge_preserves_source_aliases_and_rejects_reassignment(self):
        self.add('a','Song','鎖那','One')
        self.add('b','Other','sana','Two')
        cfg=self.lib.settings.config();cfg['artist_rules']['aliases']['サナ']='sana';self.lib.settings.set_config(cfg)
        identity=self.lib.artist_queries.facets('artist',q='鎖那')[0]['id']
        with self.assertRaises(ValueError): self.lib.settings.set_artist_aliases(identity,['サナ'],['サナ'])
        preview=self.lib.settings.set_artist_aliases(identity,['sana']);self.assertEqual(preview['merge_required'],['sana'])
        result=self.lib.settings.set_artist_aliases(identity,['sana'],{'signature':preview['merge_plan']['signature']})
        self.assertEqual(set(result['aliases']),{'sana','サナ'})
        self.assertEqual(self.lib.tracks.tracks(q='サナ')['total'],2)
        self.assertEqual(self.lib.settings.config()['artist_rules']['aliases']['サナ'],'鎖那')

    def test_remove_alias_that_supplies_entire_identity(self):
        self.add('a','Song','Jay Chou','One')
        identity=self.lib.artist_queries.facets('artist',q='周杰伦')[0]['id']
        self.assertEqual(self.lib.settings.set_artist_aliases(identity,[]),{'aliases':[],'active':False})
        self.assertEqual(self.lib.artist_queries.facets('artist',q='周杰伦'),[])
        self.assertEqual(self.lib.artist_queries.facets('artist',q='Jay Chou')[0]['name'],'Jay Chou')

    def test_album_summary_uses_all_available_tracks_even_when_filtered(self):
        self.add('a','Song','A','One',aid='one')
        self.add('b','Other','A','One',aid='one')
        self.add('gone','Gone','A','One',aid='one',available=0)
        self.add('other','Other','A','One',aid='other',root=1)
        self.lib.favorites.favorite('a',True)
        for filters in [{},{'favorite':True},{'q':'Song'},{'limit':1,'offset':1}]:
            data=self.lib.tracks.tracks(album='one',**filters)
            self.assertEqual(data['album_summary'],{'count':2,'duration':240})
            self.assertEqual(data['year'],'2020')
        self.assertIsNone(self.lib.tracks.tracks(album='missing')['album_summary'])
        self.assertNotIn('album_summary',self.lib.tracks.tracks())

    def test_empty_and_validation(self):
        self.add('a','A','A','A')
        self.assertTrue(all(v=={'items':[],'total':0} for v in self.lib.discovery.global_search('  ').values()))
        for kwargs in ({'category':'bad'},{'limit':0},{'limit':501},{'offset':-1},{'offset':2**31}):
            with self.assertRaises(ValueError): self.lib.discovery.global_search('a',**kwargs)
        with self.assertRaises(ValueError): self.lib.discovery.global_search('a'*513)
