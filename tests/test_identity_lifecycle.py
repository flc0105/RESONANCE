import io
import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from backend.library import Library
from backend import album_meta, track_meta
from backend.artist_index import ArtistRules


class IdentityLifecycleTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name); self.music=self.base/'music'; self.music.mkdir()
        self.lib=Library(self.base/'data',self.base/'config.json')
        self.lib.set_config({'roots':[{'path':str(self.music)}]})
        self.root=self.lib.roots()[0]['id']

    def add(self, tid, album, artist='Artist', available=1, composer=None):
        p=self.music/(tid+'.flac')
        if available: p.write_bytes(b'test'); st=p.stat()
        tags=[['ARTIST',artist],['ALBUMARTIST',artist]]
        if composer: tags.append(['COMPOSER',composer])
        with self.lib.db() as c:
            self.lib.index_track(c,dict(id=tid,root=self.root,rel=p.name,album_id=album,album=album,artist=artist,albumartist=artist,title=tid,codec="FLAC",available=available,tags=json.dumps(tags),size=st.st_size if available else 4,mtime=st.st_mtime_ns if available else 0))

    def artist(self, name):
        with self.lib.db() as c: return c.execute('SELECT id FROM artists WHERE name=?',(name,)).fetchone()[0]

    def artwork(self, aid, color, x):
        b=io.BytesIO(); Image.new('RGB',(48,32),color).save(b,'PNG')
        self.lib.artist_artwork.replace(aid,b.getvalue(),color+'.png')
        with self.lib.db() as c: key=c.execute('SELECT artwork_key FROM artists WHERE id=?',(aid,)).fetchone()[0]
        self.lib.artist_artwork.set_presentation(aid,dict(photo='artist-'+key+'-hero',mode='banner',x=x,y=30,blur=12))
        return key,b.getvalue()

    def test_hidden_alias_preserves_artwork_and_presentation(self):
        self.add('a','a','Yuuri'); old=self.artist('Yuuri')
        key,raw=self.artwork(old,'red',73)
        self.lib.artists.set_pin(old,True); self.lib.artists.set_pin(old,True,'composer')
        self.add('a','a','優里'); new=self.artist('優里')
        self.assertFalse(self.lib.facets('artist',q='yuuri'))
        preview=self.lib.set_artist_aliases(new,['yuuri'])['merge_plan']
        self.assertEqual(preview['groups'][0]['sources'][0]['tracks'],0)
        self.assertEqual(preview['groups'][0]['presentation'],old)
        self.lib.set_artist_aliases(new,['yuuri'],{'signature':preview['signature']})
        with self.lib.db() as c:
            self.assertEqual(self.lib.artists.require(c,new)['artwork_key'],key)
            self.assertEqual(self.lib.artist_artwork.presentation(c,new,key)['x'],73)
            self.assertTrue(self.lib.artists.require(c,new)['pinned'])
            self.assertTrue(c.execute('SELECT 1 FROM composer_pins WHERE artist_id=?',(new,)).fetchone())
        self.add('b','b','YUURI',composer='Yuuri')
        self.assertEqual(self.lib.facets('artist',q='yuuri')[0]['id'],new)
        self.assertEqual(self.lib.facets('composer',q='yuuri')[0]['id'],new)
        self.lib.set_artist_aliases(new,[])
        self.lib.artist_artwork.prune()
        self.assertEqual(self.lib.artist_artwork.original(old)[0].read_bytes(),raw)
        self.assertEqual(self.artist('Yuuri'),old)

    def test_different_artwork_choice_and_stale_preview(self):
        self.add('a','a','DAZBEE'); old=self.artist('DAZBEE')
        self.add('b','b','ダズビー'); new=self.artist('ダズビー')
        key,raw=self.artwork(old,'red',11); other,_=self.artwork(new,'blue',88)
        preview=self.lib.set_artist_aliases(new,['dazbee'])['merge_plan']
        self.lib.artist_artwork.set_presentation(old,dict(photo='artist-'+key+'-hero',mode='banner',x=55,y=30,blur=12))
        latest=self.lib.set_artist_aliases(new,['dazbee'],{'signature':preview['signature']})['merge_plan']
        self.assertNotEqual(latest['signature'],preview['signature'])
        with self.assertRaises(ValueError):
            self.lib.set_artist_aliases(new,['dazbee'],{'signature':latest['signature'],'choices':{'ダズビー':{'artwork':old,'presentation':new}}})
        self.lib.set_artist_aliases(new,['dazbee'],{'signature':latest['signature'],'choices':{'ダズビー':{'artwork':old,'presentation':old}}})
        with self.lib.db() as c: self.assertEqual(self.lib.artist_artwork.presentation(c,new,key)['x'],55)
        self.assertEqual(self.lib.artist_artwork.original(new)[0].read_bytes(),raw)
        self.assertEqual(self.lib.artist_artwork.original(old)[0].read_bytes(),raw)

    def test_normalized_alias_rules(self):
        self.assertEqual(ArtistRules({'aliases':{'Café':'Singer'}}).canonical('CAFE\u0301'),'Singer')
        with self.assertRaises(ValueError): ArtistRules({'aliases':{'Café':'A','CAFE\u0301':'B'}})
        with self.assertRaises(ValueError): ArtistRules({'aliases':{'A':'B','b':'a'}})

    def test_spelling_aliases_startup_and_restart(self):
        self.add('a','a','aimer',composer='aimer')
        self.add('b','b','Aimer')
        target=self.artist('Aimer')
        key,raw=self.artwork(target,'blue',36)
        config=self.lib.config()
        config['artist_rules']['aliases']={'aimer':'Aimer','エメ':'aimer','Cafe\u0301':'Café'}
        path=self.base/'config.json'
        path.write_text(json.dumps(config,ensure_ascii=False),encoding='utf-8')
        before=path.read_bytes()
        self.lib=Library(self.base/'data',path)
        self.assertEqual(path.read_bytes(),before)
        rules=self.lib.artists.rules
        self.assertEqual(rules.canonical('AIMER'),'Aimer')
        self.assertEqual(rules.canonical('エメ'),'Aimer')
        self.assertEqual(rules.canonical('Cafe\u0301'),'Café')
        self.assertEqual(ArtistRules(rules.config).config,rules.config)
        self.assertEqual(self.lib.facets('artist',q='aimer')[0]['id'],target)
        self.assertEqual(self.lib.facets('artist',q='aimer')[0]['count'],2)
        self.assertEqual(self.lib.facets('composer',q='aimer')[0]['id'],target)
        self.assertEqual(self.lib.artist_artwork.original(target)[0].read_bytes(),raw)
        with self.lib.db() as c:
            self.assertEqual(self.lib.artist_artwork.presentation(c,target,key)['x'],36)

    def test_spelling_aliases_confirm_and_reverse(self):
        self.add('a','a','aimer')
        old=self.artist('aimer'); key,raw=self.artwork(old,'red',62)
        self.add('b','b','Aimer'); target=self.artist('Aimer')
        p=self.lib.set_artist_aliases(target,['aimer'])['merge_plan']
        self.assertEqual(p['groups'][0]['sources'][0]['id'],old)
        self.lib.set_artist_aliases(target,['aimer'],{'signature':p['signature']})
        self.lib=Library(self.base/'data',self.base/'config.json')
        self.assertEqual(self.lib.facets('artist',q='aimer')[0]['count'],2)
        self.assertEqual(self.lib.artist_artwork.original(target)[0].read_bytes(),raw)
        with self.lib.db() as c:
            self.assertEqual(self.lib.artist_artwork.presentation(c,target,key)['x'],62)
        with self.assertRaises(ValueError): self.lib.set_artist_aliases(target,['Aimer'])
        self.lib.set_artist_aliases(target,[])
        self.assertEqual(self.artist('aimer'),old)
        self.assertEqual(self.lib.artist_artwork.original(old)[0].read_bytes(),raw)

    def test_removal_last_album_and_stale_snapshot(self):
        self.add('a','old',available=0); self.add('b','old',available=0)
        with self.lib.db() as c:
            album_meta.put(c,'old',{'description':'keep'},{'description':'custom'},{})
            c.execute("INSERT INTO album_favorites(album_id) VALUES('old')")
        p=self.lib.removal_preview(['a']); self.assertEqual(p['albums'],[])
        self.lib.remove_unavailable(p['ids'],p['safe_only'],p['personal'],p['signature'])
        p=self.lib.removal_preview(['b']); self.assertEqual(p['albums'][0]['meta'],{'description':'keep'})
        with self.lib.db() as c: album_meta.put(c,'old',{'description':'changed'},{'description':'custom'},{})
        with self.assertRaises(ValueError): self.lib.remove_unavailable(p['ids'],p['safe_only'],p['personal'],p['signature'])
        p=self.lib.removal_preview(['b']); self.lib.remove_unavailable(p['ids'],p['safe_only'],p['personal'],p['signature'])
        with self.lib.db() as c:
            self.assertEqual(album_meta.snapshot(c,'old')['meta'],{})
            self.assertIsNone(album_meta.snapshot(c,'old')['favorite'])

    def setup_merge(self, conflict=False):
        self.add('a','old',available=0); self.add('b','new')
        with self.lib.db() as c:
            album_meta.put(c,'old',{'description':'old'},{'description':'apple'},{'apple':{'id':'123','storefront':'jp'}})
            album_meta.put(c,'new',{'record_label':'label'},{'record_label':'custom'},{'apple':{'id':'456' if conflict else '123','storefront':'jp'}})
            track_meta.put(c,'a',{'meta':{'composer':['A'],'isrc':['ZZTST9900001']},'sources':{'composer':'custom','isrc':'apple'}})
            c.execute("INSERT INTO album_favorites(album_id,added) VALUES('old','2020-01-01')")
        return self.lib.merge_preview('a','b')

    def merge(self,p,**kw):
        return self.lib.merge_tracks('a','b',[None,None],signature=p['signature'],metadata_preview=[p['source']['saved_track_meta'],p['target']['saved_track_meta']],**kw)

    def test_complete_album_merge(self):
        p=self.setup_merge(); self.assertTrue(p['album_plan']['can_merge'])
        with self.assertRaises(ValueError): self.merge(p)
        self.merge(p,album_choice='merge')
        with self.lib.db() as c:
            self.assertEqual(album_meta.snapshot(c,'old')['meta'],{})
            a=album_meta.snapshot(c,'new'); self.assertEqual(a['meta'],{'description':'old','record_label':'label'}); self.assertEqual(a['favorite'],'2020-01-01')
            self.assertEqual(track_meta.saved(c,'b')['sources'],{'composer':'custom','isrc':'apple'})
            self.assertEqual(track_meta.saved(c,'a')['meta'],{})

    def test_remove_saved_identifiers_preserves_sources_and_unlocks_explicit_merge(self):
        p = self.setup_merge(True)
        self.assertFalse(p['album_plan']['can_merge'])
        with self.lib.db() as c:
            before={aid:album_meta.snapshot(c,aid) for aid in ('old','new')}
        with self.assertRaises(ValueError):
            album_meta.remove_saved_identifiers(self.lib,'old',{'apple':{'id':'stale'}})
        self.assertEqual(album_meta.read_saved_identifiers(self.lib,'old'),before['old']['identifiers'])
        for aid, snapshot in before.items():
            self.assertEqual(album_meta.remove_saved_identifiers(self.lib,aid,snapshot['identifiers']),{})
            with self.lib.db() as c:
                self.assertEqual(album_meta.snapshot(c,aid),{**snapshot,'identifiers':{}})
            if aid=='old':
                partial=self.lib.merge_preview('a','b')
                self.assertFalse(partial['album_plan']['can_merge'])
                self.assertEqual(partial['provenance_conflicts'],['isrc'])
        with self.lib.db() as c:
            self.assertEqual(track_meta.saved(c,'a')['sources']['isrc'],'apple')
        p=self.lib.merge_preview('a','b'); self.assertTrue(p['album_plan']['can_merge'])
        self.merge(p,album_choice='merge')
        with self.lib.db() as c:
            self.assertEqual(track_meta.saved(c,'b')['sources']['isrc'],'apple')
            self.assertEqual(album_meta.snapshot(c,'new')['meta'],{'description':'old','record_label':'label'})

    def test_unlinked_fields_cannot_acquire_a_new_product_evidence(self):
        self.setup_merge(True)
        for aid in ('old','new'):
            album_meta.remove_saved_identifiers(self.lib,aid,album_meta.read_saved_identifiers(self.lib,aid))
        p=self.lib.merge_preview('a','b');self.merge(p,album_choice='merge')
        with self.lib.db() as c:
            before=album_meta.snapshot(c,'new');track=track_meta.saved(c,'b')
        new={'apple':{'id':'999','storefront':'jp'}}
        with self.assertRaisesRegex(ValueError,'旧来源字段'):
            album_meta.save_identifiers(self.lib,'new',new)
        # Both album and track retained sources must be resolved; failed writes roll back.
        with self.assertRaisesRegex(ValueError,'旧来源字段'):
            album_meta.save_meta(self.lib,'new',before['meta'],{**before['sources'],'description':'custom'},identifier_changes=new)
        with self.lib.db() as c:
            self.assertEqual(album_meta.snapshot(c,'new'),before)
            self.assertEqual(track_meta.saved(c,'b'),track)
        album_meta.save_meta(self.lib,'new',before['meta'],{**before['sources'],'description':'custom'},[dict(id='b',meta=track['meta'],sources={**track['sources'],'isrc':'custom'})],new)
        self.assertEqual(album_meta.read_saved_identifiers(self.lib,'new'),new)
        with self.lib.db() as c:
            self.assertEqual(album_meta.get_meta(c,'new')['meta'],before['meta'])
            self.assertEqual(track_meta.saved(c,'b')['meta'],track['meta'])

    def test_direct_replacement_and_stale_snapshot_reject_without_partial_writes(self):
        self.add('a','album')
        old={'apple':{'id':'123'}};new={'apple':{'id':'456'}}
        album_meta.save_meta(self.lib,'album',{'description':'old'},{'description':'apple'},[dict(id='a',meta={'isrc':['JPABC2512345']},sources={'isrc':'apple'})],old)
        with self.assertRaisesRegex(ValueError,'旧来源字段'):
            album_meta.save_identifiers(self.lib,'album',new)
        with self.assertRaisesRegex(ValueError,'旧来源字段'):
            album_meta.save_meta(self.lib,'album',{'description':'new'},{'description':'apple'},identifier_changes=new,clear_tracks=True)
        with self.lib.db() as c:
            self.assertEqual(track_meta.saved(c,'a')['sources'],{'isrc':'apple'})
        with self.assertRaisesRegex(ValueError,'商品关联已变化'):
            album_meta.save_meta(self.lib,'album',{}, {},unlink_expected=new,clear_tracks=True)
        with self.assertRaisesRegex(ValueError,'曲目已变化'):
            album_meta.save_meta(self.lib,'album',{}, {},[dict(id='missing',meta={},sources={})],unlink_expected=old)
        self.assertEqual(album_meta.read_saved_identifiers(self.lib,'album'),old)
        # Reconfirming the same product is always valid.
        self.assertEqual(album_meta.save_identifiers(self.lib,'album',old,expected=old),old)
        album_meta.save_meta(self.lib,'album',{'description':'old'},{'description':'apple'},unlink_expected=old,expected_identifiers=old)
        self.assertEqual(album_meta.read_saved_identifiers(self.lib,'album'),{})
        with self.assertRaisesRegex(ValueError,'商品关联已变化'):
            album_meta.save_meta(self.lib,'album',{'description':'stale'},{'description':'apple'},expected_identifiers=old)
        with self.lib.db() as c:
            self.assertEqual(album_meta.get_meta(c,'album')['meta'],{'description':'old'})
            self.assertEqual(track_meta.saved(c,'a')['sources'],{'isrc':'apple'})

    def test_unavailable_track_source_protects_rebinding(self):
        self.add('a','album'); self.add('lost','album',available=0)
        with self.lib.db() as c:
            track_meta.put(c,'lost',dict(meta={'composer':['Old']},sources={'composer':'mora'}))
        with self.assertRaisesRegex(ValueError,'旧来源字段'):
            album_meta.save_identifiers(self.lib,'album',{'mora':{'url':'new'}})
        self.assertEqual(album_meta.read_saved_identifiers(self.lib,'album'),{})

    def test_cross_album_provenance_conflict(self):
        p=self.setup_merge(True); self.assertFalse(p['album_plan']['can_merge']); self.assertEqual(p['provenance_conflicts'],['isrc'])
        with self.assertRaises(ValueError): self.merge(p,album_choice='merge')
        with self.assertRaises(ValueError): self.merge(p,album_choice='keep')
        self.merge(p,album_choice='keep',discard_source_fields=True)
        with self.lib.db() as c:
            self.assertEqual(album_meta.snapshot(c,'old')['meta'],{'description':'old'})
            self.assertEqual(track_meta.saved(c,'b')['meta'],{'composer':['A']})
            self.assertEqual(album_meta.snapshot(c,'new')['identifiers']['apple']['id'],'456')
