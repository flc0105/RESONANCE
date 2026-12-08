import test from 'node:test'
import assert from 'node:assert/strict'
import {playbackLink,playbackTarget,inspectedId} from '../src/playback-context.js'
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
