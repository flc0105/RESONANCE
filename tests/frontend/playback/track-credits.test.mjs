import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {trackCreditRows} from '../../../frontend/src/features/playback/track-credits.js'

const detail=(group={},composer=group.Composer||['タグ'])=>({credits:{primary_artist:['鎖那'],composer,lyricist:['mora 作詞'],arranger:['mora 編曲'],producer:['mora 制作'],record_label:['sanapri'],copyright:['℗ 2025 sanapri']},track_meta:{meta:{credits:group},sources:{credits:'apple'}}})

test('one list uses only detailed roles and the tag fallback; rights last',()=>{
 const d=detail({Vocals:['鎖那'],Composer:['鎖那','samayuzame'],Lyrics:['AM 作詞'],Songwriter:['鎖那'],Arranger:['AM 編曲'],Adapter:['宮沢もよよ'],'Mixing Engineer':['米田 聖']})
 const before=structuredClone(d)
 assert.deepEqual(trackCreditRows(d),[
  ['Primary Artist',['鎖那']],['Composer',['鎖那','samayuzame']],['Vocals',['鎖那']],['Lyrics',['AM 作詞']],['Songwriter',['鎖那']],['Arranger',['AM 編曲']],['Adapter',['宮沢もよよ']],['Mixing Engineer',['米田 聖']],['Record Label',['sanapri']],['Copyright',['℗ 2025 sanapri']]
 ])
 assert.deepEqual(d,before)
})

test('missing detailed Composer uses projected original tag composer; no data produces no rows',()=>{
 for(const group of [{},{Composer:['Old']},{Songwriter:['鎖那']},{Composer:[]}]){
  const rows=trackCreditRows(detail(group,['タグ']))
  assert.deepEqual(rows.filter(([role])=>role==='Composer'),[['Composer',['タグ']]])
 }
 assert.deepEqual(trackCreditRows(detail({},[])).filter(([role])=>role==='Composer'),[])
 assert.deepEqual(trackCreditRows(detail({Composer:['C'],Lyricist:['L'],Arranger:['A'],Producer:['P']})),[['Primary Artist',['鎖那']],['Composer',['C']],['Lyricist',['L']],['Arranger',['A']],['Producer',['P']],['Record Label',['sanapri']],['Copyright',['℗ 2025 sanapri']]])
 assert.deepEqual(trackCreditRows(null),[])
 assert.deepEqual(trackCreditRows({track_meta:{meta:{credits:{Vocals:['鎖那']}}}}),[['Vocals',['鎖那']]])
})

test('projected labels use the matching album dimension independently of saved roles',()=>{
 const stats={browseTargets:{'album.saved.record_label':'record_label','album.effective.record_label':'album_effective_record_label'},creditBrowse:{prefix:'credits:',roles:{}}}
 const d={...detail({'Record Label':['Other']}),record_label_origin:'album.saved.record_label'}
 assert.deepEqual(trackCreditRows(d,stats).slice(-3,-1),[['Record Label',['Other'],'credits:Record Label'],['Record Label',['sanapri'],'record_label']])
 d.record_label_origin='album.tracks.label'
 assert.deepEqual(trackCreditRows(d,stats).at(-2),['Record Label',['sanapri'],'album_effective_record_label'])
 for(const unavailable of [null,{}])assert.deepEqual(trackCreditRows(d,unavailable).at(-2),['Record Label',['sanapri']])
})

test('credit links follow configured roles and preserve exact dynamic roles and artist identities',()=>{
 const stats={browseTargets:{'track.effective.primary_artist':'primary','track.effective.composer':'composer','track.effective.copyright':'rights'},
  creditBrowse:{prefix:'credits:',roles:{Lyrics:'writers',Lyricist:'writers','Lead Vocals':'vocals'}}}
 const d={...detail({Lyrics:['A / B'],Lyricist:['A'], 'Lead Vocals':['B'],'Mix & Master':['C','D'],constructor:['E'],'Primary Artist':['鎖那']}),albumartist:'鎖那'}
 const rows=trackCreditRows(d,stats)
 assert.deepEqual(rows.map(row=>row[2]),['primary','composer','writers','writers','vocals','credits:Mix & Master','credits:constructor','credits:Primary Artist',undefined,'rights'])
 assert.deepEqual(rows[2][1],['A / B'])
 assert.deepEqual(rows[5][1],['C','D'])
 d.albumartist_links=[{text:'鎖那',id:4}]
 assert.deepEqual(trackCreditRows(d,stats)[0],['Primary Artist',['鎖那']])
 assert.ok(trackCreditRows(d,null).every(row=>row.length===2))
 assert.equal(trackCreditRows(d,{creditBrowse:null})[2][2],undefined)
})

test('long credits scroll independently of the full panel backdrop',()=>{
 const group=Object.fromEntries(Array.from({length:100},(_,i)=>['Role '+i,['Person '+i]]))
 const rows=trackCreditRows(detail(group))
 assert.equal(rows.length,104)
 assert.deepEqual(rows.at(-1),['Copyright',['℗ 2025 sanapri']])
 const src=file=>readFileSync(new URL('../../../frontend/src/'+file,import.meta.url),'utf8')
 const panel=src('features/playback/components/TrackCreditsPanel.vue'),view=src('features/playback/PlaybackView.vue'),css=src('shared/styles/runtime.css')
 assert.equal((panel.match(/<h1>Track Credits<\/h1>/g)||[]).length,1)
 assert.equal((panel.match(/<dl\b/g)||[]).length,1)
 assert.doesNotMatch(panel,/detailedCreditRows|detailed-credits|<h2>/)
 assert.match(panel,/\.credits-stage\{[^}]*height:100%;overflow:hidden/)
 assert.match(panel,/<PlaybackBackdrop[^>]*\/>\s*<div :key="t.id" class="credits-scroll" data-more-scroll>/)
 assert.match(panel,/\.credits-scroll\{[^}]*height:100%;overflow:auto;/)
 assert.match(panel,/\.credits-content\{[^}]*flex:none;margin-block:auto/)
 assert.match(view,/trackCreditRows\(details.value\?\.id===target.value\?details.value:null,offline\?null:l.stats\)/)
 assert.match(panel,/:to="browseLocation\(browseField,value\)"/)
 assert.match(css,/\.credits-scroll\{scrollbar-gutter:stable both-edges;/)
 assert.doesNotMatch(css,/\.playback-panel\.is-credits\.has-track\{scrollbar-gutter:stable/)
})
