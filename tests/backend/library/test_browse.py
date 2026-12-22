import json
import tempfile
import unittest
from unittest.mock import patch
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
                metadata.upsert_track(c,tid,{'meta':{'credits':credits},'sources':{'credits':'apple'}})
            for aid in 'abcd':
                meta={'release_type':'Album' if aid!='b' else 'Single','record_label':'Label & Co.'}
                metadata.upsert_album(c,aid,meta,{k:'apple' for k in meta},{})
        self.d = self.lib.discovery

    def test_catalog_and_counts(self):
        catalog=self.d.browse_fields()
        self.assertEqual(catalog['defaults'],['release_type','record_label','lyrics','vocals','release_year','audio_spec','source'])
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

    def test_dynamic_roles_follow_saved_credits_and_keep_direct_links(self):
        with self.lib.database.connect() as c:
            metadata.upsert_track(c,'e1',{'meta':{'credits':{'Composer':['C'],'新职责 + A/B':['Z']}},'sources':{'credits':'custom'}})
        fields = {f['id']: f for f in self.d.browse_fields()['fields']}
        for key in ('lyrics', 'vocals', 'track_effective_composer', 'credits:Background Vocals', 'credits:新职责 + A/B'):
            self.assertTrue(fields[key]['selectable'], key)
        for role in ('Lyrics','Lyricist','Vocals','Lead Vocals','Composer'):
            self.assertFalse(fields['credits:' + role]['selectable'], role)
        self.assertFalse(fields['track_effective_copyright']['selectable'])
        self.assertEqual(self.d.stats()['browseTargets']['track.effective.copyright'], 'track_effective_copyright')
        self.assertEqual(self.d.stats()['creditBrowse']['roles']['Composer'], 'track_effective_composer')
        self.assertEqual(self.d.browse_results('credits:Lyrics', 'Alice', 'tracks')['total'], 1)
        self.assertEqual(self.d.browse_results('lyrics', 'Alice', 'tracks')['total'], 2)
        with patch.dict(browse._CREDIT_ROLES, selectable=False):
            fields = {f['id']: f for f in self.d.browse_fields()['fields']}
            self.assertFalse(fields['credits:新职责 + A/B']['selectable'])
            self.assertTrue(fields['lyrics']['selectable'])
            self.assertEqual(self.d.browse_results('credits:新职责 + A/B', 'Z', 'tracks')['items'][0]['id'], 'e1')
        with self.lib.database.connect() as c:
            metadata.upsert_track(c,'e1',{'meta':{'credits':{'Renamed':['Z']}},'sources':{'credits':'custom'}})
        fields = {f['id']: f for f in self.d.browse_fields()['fields']}
        self.assertNotIn('credits:新职责 + A/B', fields)
        self.assertTrue(fields['credits:Renamed']['selectable'])

    def test_credit_navigation_matches_catalog_and_result_membership(self):
        navigation = self.d.stats()['creditBrowse']
        ids = {field['id'] for field in self.d.browse_fields()['fields']}
        for role, name, expected in [
                ('Lyrics', 'Alice', {'a1', 'b1'}), ('Lyricist', 'Alice', {'a1', 'b1'}),
                ('Lead Vocals', 'V', {'a1', 'b1'}), ('Background Vocals', 'B', {'a1'}),
                ('Guitar "special"', 'P', {'a1'})]:
            field = navigation['roles'].get(role, navigation['prefix'] + role)
            self.assertIn(field, ids)
            results = self.d.browse_results(field, name, 'tracks')
            self.assertEqual({t['id'] for t in results['items']}, expected)

        fields, _, _ = browse.read_contract({
            'fields': [dict(id='mix', label='Mix', icon='Tag', path='track.saved.credits["Mixing Engineer"]'),
                       dict(id='music', label='Music', icon='Tag', path='track.saved.credits', roles=['Mixing Engineer', 'Producer'])],
            'defaultFields': ['mix'], 'creditRoles': {'icon':'UserRound','selectable':True}})
        with patch.object(browse, '_FIELDS', fields):
            self.assertEqual(browse.credit_navigation()['roles'], {'Mixing Engineer': 'mix', 'Producer': 'music'})
            self.assertFalse(browse.dimension('credits:Mixing Engineer').selectable)
            self.assertTrue(browse.dimension('credits:Lyrics').selectable)
        with patch.object(browse, 'SAVED', {}):
            self.assertIsNone(browse.credit_navigation())
            self.assertFalse(any(f['path']=='track.saved.credits' for f in browse.catalog(['Lyrics','Other'])['fields']))

    def test_selectability_contract(self):
        field = dict(id='artist',label='Artist',icon='UserRound',path='track.artist')
        policy = dict(icon='Music',selectable=True)
        data = dict(fields=[field],defaultFields=['artist'],creditRoles=policy)
        self.assertTrue(browse.read_contract(data)[0]['artist'].selectable)
        for invalid in [dict(field,selectable=False),dict(field,selectable=1),dict(field,selectable='true')]:
            with self.assertRaises(ValueError):
                browse.read_contract(dict(data,fields=[invalid]))
        for invalid in [None,{},dict(icon='Music'),dict(policy,selectable=1),dict(policy,icon=''),dict(policy,extra=True)]:
            with self.assertRaises(ValueError):
                browse.read_contract(dict(data,creditRoles=invalid))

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

    def fact_fixture(self):
        with self.lib.database.connect() as c:
            # Mixed specs in a single album, an arbitrary source, and disabled/offline rows.
            rows = [
                ('a1', 16, 44100, 'mora', '2010-03-01', [['YEAR','2010']]),
                ('a2', 24, 96000, 'mora', '', []),
                ('b1', 16, 44100, 'New Store / 日本', '2018-02-01', [['DATE','2018-02-01']]),
                ('c1', 32, 384000, 'Disabled', '1999', [['YEAR','1999']]),
                ('d1', 24, 192000, 'Offline', '2000', [['YEAR','2000']]),
                ('e1', 0, 48000, 'Unknown', '', [])]
            for tid,bits,rate,source,date,tags in rows:
                c.execute('UPDATE tracks SET bits=?,rate=?,source=?,date=?,tags=? WHERE id=?',
                          (bits,rate,source,date,json.dumps(tags),tid))
            c.execute("UPDATE tracks SET rel='Folder (2001)/e1.flac' WHERE id='e1'")
            metadata.upsert_album(c,'a',{'release_date':'2024-07-10'},{'release_date':'apple'},{})
            metadata.upsert_album(c,'b',{'record_label':'Label & Co.'},{'record_label':'apple'},{})
            # Track release date is not an album release date.
            metadata.upsert_track(c,'b1',{'meta':{'release_date':['2002-01-01']},'sources':{'release_date':'apple'}})

    def test_dynamic_facts_and_shared_membership(self):
        self.fact_fixture()
        self.assertEqual({r['id']:r['year'] for r in self.lib.albums.albums()['items']},
                         {'a':'2024', 'b':'2018', 'e':''})
        self.assertEqual(self.lib.tracks.tracks(album='a',limit=1)['effective_album_meta']['meta']['release_date'], '2024-07-10')
        self.assertEqual(self.lib.tracks.tracks(album='e')['year'], '')
        expected_values = {
            'release_year': [('2018',1,1),('2024',2,1)],
            'audio_spec': [('16bit/44.1kHz',2,2),('24bit/96kHz',1,1)],
            'source': [('mora',2,1),('New Store / 日本',1,1),('Unknown',1,1)]}
        for field, rows in expected_values.items():
            self.assertCountEqual(self.d.browse_values(field),
                [dict(value=v,tracks=t,albums=a) for v,t,a in rows])
        for field,value,expected in [
            ('release_year','2024',{'a1','a2'}),('release_year','2018',{'b1'}),
            ('audio_spec','16bit/44.1kHz',{'a1','b1'}),('audio_spec','24bit/96kHz',{'a2'}),
            ('source','New Store / 日本',{'b1'}),('source','mora',{'a1','a2'}),('source','Unknown',{'e1'})]:
            with self.subTest(field=field,value=value):
                result=self.d.browse_results(field,value,'tracks',limit=1)
                self.assertEqual(result['total'],len(expected))
                self.assertEqual({self.d.browse_results(field,value,'tracks',limit=1,offset=i)['items'][0]['id'] for i in range(len(expected))},expected)
                albums=self.d.browse_results(field,value,'albums')
                self.assertEqual({a['id'] for a in albums['items']},{i[0] for i in expected})
                self.assertEqual(albums['counts'],result['counts'])
                if field=='release_year':
                    self.assertEqual({a['year'] for a in albums['items']},{value})
                sample=self.lib.tracks.random_tracks({'browse_field':field,'browse_value':value},[],[],100)
                self.assertEqual(sample['total'],len(expected))
                self.assertEqual({t['id'] for t in sample['items']},expected)
                excluded=next(iter(expected))
                sample=self.lib.tracks.random_tracks({'browse_field':field,'browse_value':value},[excluded],[],100)
                self.assertEqual({t['id'] for t in sample['items']},expected-{excluded})
        self.assertEqual(self.d.browse_results('release_year','2010','tracks')['total'],0)
        self.assertEqual(self.d.browse_results('source',"' OR 1=1 --",'tracks')['total'],0)

    def test_fact_fallback_and_live_updates(self):
        self.fact_fixture()
        with self.lib.database.connect() as c:
            before='\n'.join(c.iterdump())
        for field in ('release_year','audio_spec','source'):
            self.d.browse_values(field)
        self.d.browse_results('release_year','2024','albums')
        self.lib.tracks.random_tracks({'browse_field':'audio_spec','browse_value':'24bit/96kHz'},[],[],100)
        with self.lib.database.connect() as c:
            self.assertEqual('\n'.join(c.iterdump()),before)
            # Removing adopted date exposes a single ranked album tag year, even for its untagged track.
            metadata.upsert_album(c,'a',{}, {}, {})
            c.execute("UPDATE tracks SET tags=?,date=? WHERE id='a2'",(json.dumps([['DATE','2009-01-01']]),'2009-01-01'))
            c.execute("UPDATE tracks SET bits=20,rate=11025,source='New Platform' WHERE id='e1'")
        self.assertEqual(self.d.browse_values('release_year'),[{'value':'2010','tracks':2,'albums':1},{'value':'2018','tracks':1,'albums':1}])
        self.assertEqual(self.d.browse_results('audio_spec','20bit/11.025kHz','tracks')['items'][0]['id'],'e1')
        self.assertEqual(self.d.browse_results('source','New Platform','tracks')['total'],1)
        self.assertEqual(self.d.browse_results('source','Unknown','tracks')['total'],0)
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET bits=NULL,rate=NULL,source='' WHERE id='e1'")
        self.assertNotIn('20bit/11.025kHz', {r['value'] for r in self.d.browse_values('audio_spec')})
        self.assertNotIn('New Platform', {r['value'] for r in self.d.browse_values('source')})
        self.assertNotIn('', {r['value'] for r in self.d.browse_values('source')})
        with self.lib.database.connect() as c:
            c.execute("UPDATE library SET enabled=0 WHERE id='on'")
        for field in ('release_year','audio_spec','source'):
            self.assertEqual(self.d.browse_values(field),[])

    def test_http(self):
        try:
            from flask import Flask
        except ImportError:
            self.skipTest('Flask required')
        from backend.api.browse import create_blueprint
        from backend.api.http import install_http_handlers
        app = Flask(__name__); install_http_handlers(app); app.register_blueprint(create_blueprint(self.d)); self.client = app.test_client()
        self.assertEqual(self.client.get('/api/browse/fields').status_code,200)
        self.fact_fixture()
        for field,value,total in [('release_year','2024',2),('audio_spec','16bit/44.1kHz',2),('source','New Store / 日本',1)]:
            self.assertEqual(self.client.get('/api/browse/values',query_string={'field':field}).status_code,200)
            self.assertEqual(self.client.get('/api/browse/results',query_string={'field':field,'value':value,'scope':'tracks'}).json['total'],total)
        # Restore the fixture label used by the original HTTP regression.
        with self.lib.database.connect() as c:
            metadata.upsert_album(c,'a',{'release_date':'2024-07-10','record_label':'Label & Co.'},{'release_date':'apple','record_label':'apple'},{})
        self.assertEqual(self.client.get('/api/browse/values',query_string={'field':'lyrics'}).status_code,200)
        self.assertEqual(self.client.get('/api/browse/results',query_string={'field':'record_label','value':'Label & Co.','scope':'tracks'}).json['total'],3)
        for url,query in [('/api/browse/values',{'field':'bad'}),('/api/browse/results',{'field':'lyrics','value':''}),('/api/browse/results',{'field':'lyrics','value':'Alice','scope':'bad'})]:
            self.assertEqual(self.client.get(url,query_string=query).status_code,400)

    def test_contract_extensible_without_query_changes(self):
        data={'fields':[{'id':'outer','label':'Outer','icon':'PenLine','path':'track.saved.composer'},
                        {'id':'genres','label':'Genres','icon':'Tag','path':'album.saved.genre'}],
              'defaultFields':['outer'],'creditRoles':{'icon':'UserRound','selectable':True}}
        fields,_,_=browse.read_contract(data)
        with self.lib.database.connect() as c:
            self.assertTrue(browse.available(fields['outer']))
            metadata.upsert_track(c,'a1',{'meta':{'composer':['Outer Only']},'sources':{'composer':'custom'}})
            sql,args=browse_repository.membership(c, fields['outer'])
            self.assertEqual({r['value'] for r in c.execute(sql,args)}, {'Outer Only'})
            metadata.upsert_track(c,'a1',{'meta':{'genre':['Baroque']},'sources':{'genre':'custom'}})
            active=browse.Dimension('track_genre','Genre','Music','track.saved.genre')
            self.assertTrue(browse.available(active))
            sql,args=browse_repository.membership(c,active); self.assertIn('Baroque',{r['value'] for r in c.execute(sql,args)})
            metadata.upsert_album(c,'a',{'genre':['Rock','Pop']},{'genre':'custom'},{})
            sql,args=browse_repository.membership(c, fields['genres']); self.assertEqual({r['value'] for r in c.execute(sql,args)},{'Rock','Pop'})
        for scope,field in [('track','composer'),('album','genre'),('album_fact','source'),('track_fact','release_year'),('track_fact','arbitrary_sql')]:
            bad={'fields':[dict(id='bad',label='Bad',icon='Tag',scope=scope,field=field)],'defaultFields':['bad'],'creditRoles':data['creditRoles']}
            with self.assertRaises(ValueError):browse.read_contract(bad)
        data['fields'][0]['path']='track.saved.not_a_field'
        fields,_,_=browse.read_contract(data)
        self.assertFalse(browse.available(fields['outer']))
        with self.lib.database.connect() as c:
            sql,args=browse_repository.membership(c, fields['outer'])
            self.assertEqual(c.execute(sql,args).fetchall(),[])

    def test_configured_fields_share_list_detail_and_random(self):
        self.fact_fixture()
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET codec='FLAC',bits=24,rate=44100 WHERE id='a1'")
            c.execute("UPDATE tracks SET codec='MP3',bits=16,rate=96000 WHERE id='a2'")
            c.execute("UPDATE tracks SET tags=? WHERE id='a1'",(json.dumps([['ALBUMARTIST','Primary'],['LABEL','Tag label'],['COPYRIGHT','Tag rights']]),))
        facts=self.lib.tracks.tracks(album='a',limit=1)['facts']
        self.assertEqual(facts['album.audio.specs'],[(16,96000),(24,44100)])
        self.assertEqual(facts['album.audio.codecs'],['FLAC','MP3'])
        for field,value,ids in [
            ('album_audio_specs','16bit/96kHz',{'a1','a2'}),
            ('track_audio_codec','FLAC',{'a1'}),('track_effective_primary_artist','Primary',{'a1'}),
            ('album_effective_record_label','Tag label',{'a1','a2'}),
            ('album_effective_copyright','Tag rights',{'a1','a2'}),
            ('track_source_id','mora',{'a1','a2'}),
        ]:
            with self.subTest(field=field):
                self.assertIn(value,[r['value'] for r in self.d.browse_values(field)])
                self.assertEqual({t['id'] for t in self.d.browse_results(field,value,'tracks')['items']},ids)
                self.assertEqual({t['id'] for t in self.lib.tracks.random_tracks({'browse_field':field,'browse_value':value},[],[],100)['items']},ids)
        for descriptor in self.d.browse_fields()['fields']:
            self.d.browse_values(descriptor['id'])

    def test_all_dimensions_share_counts_pages_and_sampling(self):
        self.fact_fixture()
        with self.lib.database.connect() as c:
            metadata.upsert_album(c,'b',{'release_type':'Single','record_label':'Label & Co.'},{},{})
            tags = [['GENRE','Jazz'],['COMPOSER','A & B'],['COPYRIGHT','Author'],
                    ['ALBUMARTIST','Album A'],['LABEL','Label'],['DATE','2019-10-01']]
            c.execute("UPDATE tracks SET channels=2,disc=1,codec='FLAC',tags=?,mtime=1234000000000000000 WHERE album_id='a'",
                      (json.dumps(tags),))
            meta = dict(composer=['Outer'], credits={'Mixing Engineer':['X']})
            metadata.upsert_track(c,'a2',{'meta':meta,'sources':{}})
        for field in self.d.browse_fields()['fields']:
            key = field['id']
            with self.subTest(field=key):
                rows = self.d.browse_values(key)
                self.assertTrue(rows)
                for row in rows:
                    value = row['value']
                    tracks = self.d.browse_results(key,value,'tracks')
                    albums = self.d.browse_results(key,value,'albums')
                    sample = self.lib.tracks.random_tracks({'browse_field':key,'browse_value':value},[],[],100)
                    self.assertEqual(len(albums['items']), row['albums'])
                    self.assertEqual(len(tracks['items']), row['tracks'])
                    self.assertEqual(sample['total'], row['tracks'])
                    self.assertEqual({r['id'] for r in tracks['items']}, {r['id'] for r in sample['items']})
        beyond = self.d.browse_results('track_effective_genre','Jazz','albums',limit=1,offset=5)
        self.assertEqual(beyond,dict(items=[],total=1,counts=dict(albums=1,tracks=2)))
        with self.lib.database.connect() as c:
            metadata.upsert_track(c,'a1',{'meta':{'genre':[]},'sources':{}})
        self.assertEqual(self.d.browse_results('track_effective_genre','Jazz','tracks')['total'],1)

    def test_facts_do_not_load_overlays_and_multiple_fields_can_coexist(self):
        self.fact_fixture()
        with self.lib.database.connect() as c:
            trace = []
            c.set_trace_callback(trace.append)
            for key in ('album_audio_specs','track_source_id','track_file_extension'):
                sql,args = browse_repository.membership(c,browse.dimension(key))
                self.assertTrue(c.execute(sql,args).fetchall())
            self.assertFalse(any(table in sql.lower() for sql in trace
                                 for table in ('album_meta','track_meta','create temp')))
            first = browse.Dimension('one','One','Tag','track.tag.YEAR')
            second = browse.Dimension('two','Two','Tag','track.tag.DATE')
            sql,args = browse_repository.membership(c,first)
            other,params = browse_repository.membership(c,second)
            self.assertEqual({r['value'] for r in c.execute(sql,args)}, {'2010'})
            self.assertEqual({r['value'] for r in c.execute(other,params)}, {'2018-02-01'})
