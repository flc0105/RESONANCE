import test from 'node:test'
import assert from 'node:assert/strict'
import {playbackLink,playbackTarget,inspectedId,replacePlaybackLink,playbackTabs} from '../../../frontend/src/features/playback/playback-context.js'
test('inspected track survives all four tabs independently of playback',()=>{
 let route={path:'/info',query:{id:'selected'}}
 for(const path of ['/signal','/lyrics','/now-playing','/info','/credits']) {
  route=playbackLink(route,path)
  assert.deepEqual(route,{path,query:{id:'selected'}})
  assert.equal(playbackTarget(route,{id:'playing'}),'selected')
  assert.equal(playbackTarget(route,null),'selected')
 }
})
test('ordinary playback follows the current song',()=>{
 const r={path:'/lyrics',query:{}}
 assert.equal(playbackLink(r,'/info'),'/info')
 assert.equal(playbackTarget(r,{id:'current'}),'current')
 assert.equal(playbackTarget(r,null),null)
})
test('selection does not leak into library or queue routes',()=>{
 const r={path:'/info',query:{id:'selected'}}
 assert.equal(playbackLink(r,'/albums'),'/albums')
 assert.equal(playbackLink(r,'/queue'),'/queue')
 assert.equal(inspectedId({path:'/folders',query:{id:'selected'}}),null)
 assert.equal(inspectedId({path:'/info',query:{id:['x','y']}}),null)
})

test('all playback tab combinations replace only within the same context',()=>{
 for(const from of playbackTabs)for(const to of playbackTabs){
  const current={path:from,query:{}}
  const preview={path:from,query:{id:'B'}}
  assert.equal(replacePlaybackLink(current,playbackLink(current,to)),true)
  assert.equal(replacePlaybackLink(preview,playbackLink(preview,to)),true)
  assert.equal(replacePlaybackLink(preview,to),false)
  assert.equal(replacePlaybackLink(current,{path:to,query:{id:'B'}}),false)
  assert.equal(replacePlaybackLink(preview,{path:to,query:{id:'C'}}),false)
 }
})
test('library, queue and menu remain independent history entries',()=>{
 for(const path of ['/albums/123','/artists/1','/composers/2','/queue','/menu','/downloads']){
  assert.equal(replacePlaybackLink({path},'/lyrics'),false)
  assert.equal(replacePlaybackLink({path:'/lyrics'},path),false)
  assert.equal(replacePlaybackLink({path},path),false)
 }
})
