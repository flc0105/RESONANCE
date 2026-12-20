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

test('long credits keep all entries and use the existing playback scroll container',()=>{
 const group=Object.fromEntries(Array.from({length:100},(_,i)=>['Role '+i,['Person '+i]]))
 const rows=trackCreditRows(detail(group))
 assert.equal(rows.length,104)
 assert.deepEqual(rows.at(-1),['Copyright',['℗ 2025 sanapri']])
 const src=file=>readFileSync(new URL('../../../frontend/src/'+file,import.meta.url),'utf8')
 const panel=src('features/playback/components/TrackCreditsPanel.vue'),view=src('features/playback/PlaybackView.vue'),css=src('shared/styles/runtime.css')
 assert.equal((panel.match(/<h1>Track Credits<\/h1>/g)||[]).length,1)
 assert.equal((panel.match(/<dl\b/g)||[]).length,1)
 assert.doesNotMatch(panel,/detailedCreditRows|detailed-credits|<h2>/)
 assert.match(panel,/\.credits-stage\{[^}]*min-height:100%;display:flex;flex-direction:column;/)
 assert.match(panel,/\.credits-content\{[^}]*flex:none;margin-block:auto/)
 assert.match(css,/\.playback-panel\{[^}]*overflow:auto/)
 assert.match(view,/trackCreditRows\(details.value\?\.id===target.value\?details.value:null\)/)
 assert.match(view,/panel.value.scrollTop=0/)
 assert.match(css,/\.playback-panel\.is-credits\.has-track\{scrollbar-gutter:stable both-edges;/)
 assert.match(css,/\.playback-panel\.is-credits\.has-track:hover/)
 assert.doesNotMatch(panel+view,/credits-scroll|credits-viewport|createCreditsScroll/)
})
