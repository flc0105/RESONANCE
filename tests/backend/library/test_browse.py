import json
import tempfile
import unittest
from pathlib import Path
from backend.library.discovery import browse, browse_repository
from backend.library.service import Library
from backend.metadata import repository as metadata


class BrowseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.lib = Library(base/'data', base/'config.json')
        with self.lib.database.connect() as c:
            c.executemany('INSERT INTO library(id,name,path,enabled,position) VALUES(?,?,?,?,?)',
                          [('on','On',str(base/'on'),1,0),('off','Off',str(base/'off'),0,1)])
            for tid, aid, library, available, credits in [
                ('a1','a','on',1,{'Lyrics':['A / B','Alice'],'Lyricist':['Alice'],'Vocals':['V'],'Lead Vocals':['V'],'Background Vocals':['B'], 'Guitar "special"':['P']}),
                ('a2','a','on',1,{'Lyrics':['Other'],'Background Vocals':['V']}),
                ('b1','b','on',1,{'Lyricist':['Alice'],'Lead Vocals':['V']}),
                ('c1','c','off',1,{'Lyrics':['Alice'],'Hidden Role':['X']}),
                ('d1','d','on',0,{'Lyrics':['Alice'],'Offline Role':['X']}),
                ('e1','e','on',1,{'Songwriter':['Alice']})]:
                self.lib.indexer.index_track(c,dict(id=tid,album_id=aid,library_id=library,rel=tid+'.flac',album=aid,artist='Artist',albumartist='Artist',title=tid,tags=json.dumps([['LYRICIST','Tag Only']]),available=available))
                metadata.upsert_track(c,tid,{'meta':{'credits':credits,'lyricist':['Outer Only']},'sources':{'credits':'apple','lyricist':'mora'}})
            for aid in 'abcd':
                meta={'release_type':'Album' if aid!='b' else 'Single','record_label':'Label & Co.'}
                metadata.upsert_album(c,aid,meta,{k:'apple' for k in meta},{})
        self.d = self.lib.discovery

    def test_catalog_and_counts(self):
        catalog=self.d.browse_fields()
        self.assertEqual(catalog['defaults'],['release_type','record_label','lyrics','vocals'])
        self.assertEqual(catalog['fields'][0]['icon'],'Disc3')
        ids={f['id'] for f in catalog['fields']}
        self.assertIn('credits:Guitar "special"',ids)
        self.assertNotIn('credits:Hidden Role',ids); self.assertNotIn('credits:Offline Role',ids)
        self.assertEqual(self.d.browse_values('lyrics'),[{'value':'A / B','tracks':1,'albums':1},{'value':'Alice','tracks':2,'albums':2},{'value':'Other','tracks':1,'albums':1}])
        self.assertEqual(self.d.browse_values('vocals'),[{'value':'V','tracks':2,'albums':2}])
        self.assertEqual(self.d.browse_values('record_label'),[{'value':'Label & Co.','tracks':3,'albums':2}])
        self.assertEqual(self.d.browse_values('release_type'),[{'value':'Album','tracks':2,'albums':1},{'value':'Single','tracks':1,'albums':1}])
        self.assertEqual(self.d.browse_values('credits:Guitar "special"'),[{'value':'P','tracks':1,'albums':1}])
        self.assertEqual(self.d.browse_values('credits:Background Vocals'),[{'value':'B','tracks':1,'albums':1},{'value':'V','tracks':1,'albums':1}])

    def test_results_and_random_use_same_membership(self):
        for field,value,expected in [('lyrics','Alice',{'a1','b1'}),('vocals','V',{'a1','b1'}),('record_label','Label & Co.',{'a1','a2','b1'}),('release_type','Album',{'a1','a2'}),('credits:Guitar "special"','P',{'a1'})]:
            first=self.d.browse_results(field,value,'tracks',limit=1,sort='title')
            self.assertEqual(first['total'],len(expected))
            pages=[self.d.browse_results(field,value,'tracks',limit=1,offset=i,sort='title')['items'][0]['id'] for i in range(len(expected))]
            self.assertEqual(set(pages),expected); self.assertEqual(len(pages),len(set(pages)))
            albums=self.d.browse_results(field,value,'albums')
            self.assertEqual({a['id'] for a in albums['items']},{i[0] for i in expected})
            self.assertEqual(albums['counts'],first['counts'])
            result=self.lib.tracks.random_tracks({'browse_field':field,'browse_value':value},[],[],100)
            self.assertEqual(result['total'],len(expected)); self.assertEqual({t['id'] for t in result['items']},expected)
            result=self.lib.tracks.random_tracks({'browse_field':field,'browse_value':value},[pages[0]],[],100)
            self.assertEqual({t['id'] for t in result['items']},expected-{pages[0]})
        # An album card represents the complete album, while the group playback matches only the credited tracks.
        self.assertEqual(self.d.browse_results('lyrics','Alice','albums')['items'][0]['count'],2)
        self.assertEqual(self.d.browse_results('lyrics','Missing','tracks'),{'items':[],'total':0,'counts':{'tracks':0,'albums':0}})

    def test_changes_visible_without_index_and_validation(self):
        with self.lib.database.connect() as c:
            metadata.delete_track(c,'a1'); c.execute("UPDATE library SET enabled=0 WHERE id='on'")
        self.assertEqual(self.d.browse_values('lyrics'),[])
        with self.lib.database.connect() as c:c.execute("UPDATE library SET enabled=1 WHERE id='on'")
        self.assertEqual(self.d.browse_results('lyrics','Alice','tracks')['total'],1)
        self.assertNotIn('credits:Guitar "special"',{f['id'] for f in self.d.browse_fields()['fields']})
        for selection in [{'browse_field':'lyrics'},{'browse_value':'Alice'},{'browse_field':'bad','browse_value':'Alice'},{'browse_field':'lyrics','browse_value':''}]:
            with self.assertRaises(ValueError):self.lib.tracks.random_tracks(selection,[],[],1)
        self.assertEqual(self.d.browse_results('lyrics',"Alice' OR 1=1 --",'tracks')['total'],0)

    def test_http(self):
        try:
            from flask import Flask
        except ImportError:
            self.skipTest('Flask required')
        from backend.api.browse import create_blueprint
        from backend.api.http import install_http_handlers
        app = Flask(__name__); install_http_handlers(app); app.register_blueprint(create_blueprint(self.d)); self.client = app.test_client()
        self.assertEqual(self.client.get('/api/browse/fields').status_code,200)
        self.assertEqual(self.client.get('/api/browse/values',query_string={'field':'lyrics'}).status_code,200)
        self.assertEqual(self.client.get('/api/browse/results',query_string={'field':'record_label','value':'Label & Co.','scope':'tracks'}).json['total'],3)
        for url,query in [('/api/browse/values',{'field':'bad'}),('/api/browse/results',{'field':'lyrics','value':''}),('/api/browse/results',{'field':'lyrics','value':'Alice','scope':'bad'})]:
            self.assertEqual(self.client.get(url,query_string=query).status_code,400)

    def test_contract_extensible_without_query_changes(self):
        data={'fields':[{'id':'outer','label':'Outer','icon':'PenLine','scope':'track','field':'lyricist'},
                        {'id':'genres','label':'Genres','icon':'Tag','scope':'album','field':'genre'}],
              'defaultFields':['outer'],'creditRoleIcon':'UserRound'}
        fields,_,_=browse.read_contract(data)
        with self.lib.database.connect() as c:
            sql,args=browse_repository.membership(fields['outer']); self.assertEqual({r['value'] for r in c.execute(sql,args)},{'Outer Only'})
            metadata.upsert_album(c,'a',{'genre':['Rock','Pop']},{'genre':'custom'},{})
            sql,args=browse_repository.membership(fields['genres']); self.assertEqual({r['value'] for r in c.execute(sql,args)},{'Rock','Pop'})
        data['fields'][0]['field']='not_a_field'
        with self.assertRaises(ValueError):browse.read_contract(data)
