import io
import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from backend.library.service import Library
from backend.metadata.album import save_meta


class ComposerIndexTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.lib = Library(self.base/'data', self.base/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(self.lib.data.parent / 'fixture-r')))

    def add(self, tid, artist, composer, codec='FLAC', album_id='album'):
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c, dict(id=tid,library_id='r', rel=tid+'.flac',album_id=album_id,album='Album',title=tid,artist=artist,albumartist=artist,codec=codec,available=1,cover='album-cover',tags=json.dumps([['ARTIST',artist],['ALBUMARTIST',artist],['COMPOSER',composer],['TCOM','Wrong']])))

    def composers(self):
        return {r['name']:r for r in self.lib.artist_queries.facets('composer')}

    def test_shared_identity_and_strict_role_artwork(self):
        self.add('a','Aimer','TK & Other'); self.add('b','TK','tk'); self.add('c','TK','Someone Else'); self.add('d','Aimer','MP3 Composer','MP3')
        performers={r['name']:r for r in self.lib.artist_queries.facets('artist')}
        composers=self.composers(); self.assertEqual(set(composers),{'TK','Other','Someone Else'})
        tk=composers['TK']; self.assertEqual(tk['id'],performers['TK']['id']); self.assertEqual(tk['count'],2)
        self.assertIsNone(tk['cover']); self.assertEqual(performers['TK']['cover'],'album-cover')
        detail=self.lib.artist_queries.artist_detail(tk['id'],'composer'); self.assertEqual(detail['artist']['count'],2); self.assertEqual(detail['primary'][0]['count'],4); self.assertEqual(detail['appearances'],[]); self.assertIsNone(detail['artist']['cover'])
        self.assertEqual({x['id'] for x in self.lib.tracks.tracks(composer_id=tk['id'])['items']},{'a','b'})
        self.assertEqual({x['id'] for x in self.lib.tracks.random_tracks({'composer_id':str(tk['id'])},[],[],10)['items']},{'a','b'})
        self.lib.favorites.favorite('a',True);self.lib.favorites.favorite('c',True)
        self.assertEqual(self.lib.artist_queries.artist_detail(tk['id'],'composer')['favorite_count'],1)
        self.assertEqual([x['id'] for x in self.lib.tracks.tracks(composer_id=tk['id'],favorite=True)['items']],['a'])
        self.assertEqual(self.lib.tracks.track('a',True)['composer_links'][0],{'id':tk['id'],'text':'TK'})
        img=io.BytesIO(); Image.new('RGB',(64,64),'red').save(img,format='PNG')
        self.lib.artist_artwork.replace(tk['id'],img.getvalue(),'tk.png')
        self.assertEqual(self.composers()['TK']['cover'],{r['name']:r for r in self.lib.artist_queries.facets('artist')}['TK']['cover'])
        self.assertTrue(self.lib.artist_queries.artist_detail(tk['id'],'composer')['artist']['photo'])
        self.lib.artist_artwork.delete(tk['id']);self.assertIsNone(self.composers()['TK']['cover'])
        self.assertNotIn('Other',{r['name']:r for r in self.lib.artist_queries.facets('artist','all')})
        self.assertEqual([r['id'] for r in self.lib.artist_queries.facets('composer',q='tK')],[tk['id']])

    def test_credits_create_composers_and_share_identities_across_tracks(self):
        self.add('a','Singer','Original & Shared')
        self.add('b','Other Singer','Catalog Composer')
        self.add('c','Performer Only','Unavailable Composer')
        self.add('d','Other Singer','Hidden Composer')
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET available=0 WHERE id='c'")
            c.execute("INSERT INTO library(id,name,path,enabled,position) VALUES('hidden','Hidden','/hidden',0,1)")
            c.execute("UPDATE tracks SET library_id='hidden' WHERE id='d'")
        group={'Composer':['Shared','catalog composer','New Composer','Singer','Unavailable Composer','Hidden Composer'], 'Vocals':['Singer']}
        save_meta(self.lib,'album',{}, {},[{'id':'a','meta':{'credits':group},'sources':{'credits':'apple'}}])
        before={name.casefold(): item for name,item in self.composers().items()}
        self.assertEqual(set(before),{name.casefold() for name in group['Composer']})
        detail=self.lib.tracks.track('a',True)
        self.assertEqual(detail['credits']['composer'],group['Composer'])
        self.assertEqual(detail['composer_links'],[
            {'text':name,'id':before[name.casefold()]['id']} for name in group['Composer']])
        catalog=before['catalog composer']['id']
        self.assertEqual(self.lib.artist_queries.artist_detail(catalog,'composer')['artist']['name'].casefold(),'catalog composer')
        self.assertEqual({x['id'] for x in self.lib.tracks.tracks(composer_id=catalog)['items']},{'a','b'})
        self.assertEqual({name.casefold(): item for name,item in self.composers().items()},before)
        self.assertNotIn('composer',detail['track_meta']['meta'])
        self.assertEqual(detail['track_meta']['meta']['credits'],group)
        # Explicit aliases use the same existing identity, without changing the display text.
        self.lib.settings.set_artist_aliases(catalog,['別名'])
        group['Composer']=['別名']
        save_meta(self.lib,'album',{}, {},[{'id':'a','meta':{'credits':group},'sources':{'credits':'apple'}}])
        self.assertEqual(self.lib.tracks.track('a',True)['composer_links'],[{'text':'別名','id':catalog}])
        # The raw COMPOSER tag still resolves to its visible identities.
        save_meta(self.lib,'album',{}, {},[{'id':'a','meta':{},'sources':{},'remove':['credits']}])
        self.add('e','Other Singer','Original')
        self.assertEqual(self.lib.tracks.track('a',True)['composer_links'],
                         [{'text':name,'id':self.composers()[name]['id']} for name in ('Original','Shared')])

    def test_original_composer_index_refreshes_across_restart(self):
        self.add('a','Artist','One');self.add('b','Artist','one');old=self.composers()['One']['id']
        from backend.metadata.repository import upsert_track
        with self.lib.database.connect() as c:
            upsert_track(c, 'a', {'meta': {'composer': []}, 'sources': {'composer': 'custom'}})
            upsert_track(c, 'b', {'meta': {'composer': ['Ignored']}, 'sources': {'composer': 'mora'}})
            c.execute("UPDATE tracks SET tags=? WHERE id='b'", (json.dumps([['COMPOSER','Two']]),))
        self.assertEqual(set(self.composers()),{'One','Two'})
        self.assertEqual(self.composers()['One']['id'],old)
        with self.lib.database.connect() as c: c.execute("UPDATE tracks SET available=0 WHERE id='a'")
        self.assertEqual(set(self.composers()),{'Two'})
        self.lib=Library(self.base/'data',self.base/'config.json'); self.assertEqual(set(self.composers()),{'Two'})
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(self.lib.data.parent / 'fixture-r')))
        with self.lib.database.connect() as c: c.execute("DELETE FROM tracks WHERE id='b'")
        self.assertEqual(self.composers(),{})

    def test_independent_pins_and_role_quantity_sort(self):
        # Alpha has more works but fewer albums; Zeta has two distinct albums.
        for i in range(3): self.add('a'+str(i),'Alpha','Alpha',album_id='one')
        self.add('z1','Zeta','Zeta',album_id='two')
        self.add('z2','Zeta','Zeta',album_id='three')
        self.add('b','Beta','Beta',album_id='four')
        names=lambda role,**kw:[r['name'] for r in self.lib.artist_queries.facets(role,**kw)]
        self.assertEqual(names('artist',sort='count'),['Zeta','Alpha','Beta'])
        self.assertEqual(names('composer',sort='count'),['Alpha','Zeta','Beta'])
        alpha=self.composers()['Alpha']['id']; zeta=self.composers()['Zeta']['id']
        self.lib.artists.set_pin(alpha,True)
        # Reopen a database with the v179 schema, preserving its artist pins.
        with self.lib.database.connect() as c: c.execute('DROP TABLE composer_pins')
        self.lib=Library(self.base/'data',self.base/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(self.lib.data.parent / 'fixture-r')))
        self.assertEqual(names('artist',pinned=True),['Alpha'])
        self.assertEqual(names('composer',pinned=True),[])
        self.lib.artists.set_pin(zeta,True,role='composer')
        self.assertEqual(names('composer',pinned=True),['Zeta'])
        self.assertEqual(names('artist',pinned=True),['Alpha'])
        self.assertEqual(names('artist',sort='count'),['Alpha','Zeta','Beta'])
        self.assertEqual(names('composer',sort='count'),['Zeta','Alpha','Beta'])
        self.assertFalse(self.lib.artist_queries.artist_detail(alpha,'composer')['artist']['pinned'])
        self.assertTrue(self.lib.artist_queries.artist_detail(zeta,'composer')['artist']['pinned'])
        self.assertFalse(self.lib.artist_queries.artist_detail(zeta)['artist']['pinned'])
        self.lib=Library(self.base/'data',self.base/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(self.lib.data.parent / 'fixture-r')))
        self.assertEqual(names('composer',pinned=True),['Zeta'])
        self.assertEqual(names('artist',pinned=True),['Alpha'])
        self.lib.artists.set_pin(zeta,False,role='composer')
        self.assertEqual(names('composer',pinned=True),[])
        self.assertEqual(names('artist',pinned=True),['Alpha'])
        with self.lib.database.connect() as c: c.execute("UPDATE tracks SET available=0 WHERE id='z2'")
        self.assertEqual(names('artist',sort='count'),['Alpha','Beta','Zeta'])
        self.assertEqual(names('composer',sort='count'),['Alpha','Beta','Zeta'])
        with self.assertRaises(ValueError): self.lib.artists.set_pin(alpha,True,role='bad')
