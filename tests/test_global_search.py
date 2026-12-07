import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.library import Library, norm


class GlobalSearchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        roots = [base / 'music', base / 'cd']
        for root in roots: root.mkdir()
        self.lib = Library(base/'data', base/'config.json')
        self.lib.set_config({'roots':[{'path':str(p)} for p in roots], 'artist_rules':{
            'aliases':{'Jay Chou':'周杰伦','周杰倫':'周杰伦'}, 'separators':[' & '], 'protected_names':['MYTH & ROID']}})
        self.roots = [r['id'] for r in self.lib.roots()]

    def add(self, tid, title, artist, album, primary=None, aid=None, root=0, available=1, rel=None, date='2020', source='Qobuz'):
        primary = primary or artist; aid = aid or album; rel = rel or tid+'.flac'
        with self.lib.db() as c:
            self.lib.index_track(c, dict(id=tid, root=self.roots[root], rel=rel, title=title, artist=artist,
                albumartist=primary, album=album, album_id=aid, available=available, source=source,
                tags=json.dumps([['ARTIST',artist],['ALBUMARTIST',primary]]), date=date, duration=120,
                search=norm(' '.join([title,artist,album,primary,date,rel,source]))))

    def page(self, q, kind, **kwargs): return self.lib.global_search(q, kind, **kwargs)
    def ids(self, q, kind, **kwargs): return [r['id'] for r in self.page(q,kind,**kwargs)['items']]

    def test_artist_identity_alias_guest_protected_and_unavailable(self):
        self.add('a','Song','Jay Chou','One')
        self.add('b','Other','周杰伦','One','周杰伦')
        self.add('c','Guest Song','MYTH & ROID & Guest','One','周杰倫')
        self.add('d','Missing','Guest','Lost',available=0)
        for q in ['周杰伦','周杰倫',' jay CHOU ']:
            result=self.lib.global_search(q)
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
        self.assertEqual(self.lib.facets('artist',q='Guest'),[])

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
        self.assertEqual(self.lib.albums(q='Hit')['total'],2)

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
            overview=self.lib.global_search('music')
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
        self.lib.collections.favorite('t00',True)
        self.assertEqual(self.page('music','tracks')['total'],15)
        self.assertEqual(self.lib.tracks(favorite=True)['total'],1)

    def test_empty_and_validation(self):
        self.add('a','A','A','A')
        self.assertTrue(all(v=={'items':[],'total':0} for v in self.lib.global_search('  ').values()))
        for kwargs in ({'category':'bad'},{'limit':0},{'limit':501},{'offset':-1},{'offset':2**31}):
            with self.assertRaises(ValueError): self.lib.global_search('a',**kwargs)
        with self.assertRaises(ValueError): self.lib.global_search('a'*513)
