import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {createNavigationHistory} from '../frontend/src/app/navigation-history.js'

// A controlled RouterHistory adapter: successful push/replace and pop (including rejected pop).
// Native traversal is intentionally not deduplicated by the adapter.
function setup(initial=['/home'],start=initial.length-1,bounded=false){
  const stack=initial.slice(),listeners=new Set(),after=new Set(),moves=[]
  let cursor=start,route={fullPath:stack[cursor]}
  const history={
    push(path){stack.splice(cursor+1);stack.push(path);cursor++},
    replace(path){stack[cursor]=path},
    listen(fn){listeners.add(fn);return ()=>listeners.delete(fn)}
  }
  function done(path,failure){const from=route,to={fullPath:path};if(!failure){route=to;router.currentRoute.value=to}after.forEach(fn=>fn(to,from,failure))}
  function native(delta,reject=false){
    const next=cursor+delta;if(next<0||next>=stack.length)return
    const from=stack[cursor],to=stack[next];listeners.forEach(fn=>fn(to,from,{delta}));if(!reject)cursor=next
    done(to,reject?new Error('aborted'):undefined)
  }
  const router={options:{history},currentRoute:{value:route},resolve:path=>({fullPath:path}),afterEach(fn){after.add(fn);return ()=>after.delete(fn)},go(delta){moves.push(delta);native(delta)}}
  const originalPush=history.push,originalReplace=history.replace
  const nav=createNavigationHistory(router,{bounded})
  const visit=(path,replace=false)=>{history[replace?'replace':'push'](path);done(path)}
  return {nav,visit,native,moves,route:()=>route.fullPath,stack,history,originalPush,originalReplace,listeners,after,fail:path=>done(path,new Error('aborted'))}
}
test('shell arrows skip older duplicate visits in both directions without rewriting native history',()=>{
  const f=setup();for(const path of ['/albums','/artists/7','/albums','/artists/8'])f.visit(path)
  f.nav.back();assert.equal(f.route(),'/albums');f.nav.back();assert.equal(f.route(),'/artists/7');f.nav.back();assert.equal(f.route(),'/home')
  assert.deepEqual(f.moves,[-1,-1,-2]);f.nav.forward();assert.equal(f.route(),'/artists/7');f.nav.forward();assert.equal(f.route(),'/albums');f.nav.forward();assert.equal(f.route(),'/artists/8')
  assert.deepEqual(f.moves,[-1,-1,-2,2,1,1]);f.nav.forward();assert.equal(f.moves.length,6)
  assert.deepEqual(f.stack,['/home','/albums','/artists/7','/albums','/artists/8'])
  f.native(-3);assert.equal(f.route(),'/albums');f.nav.forward();assert.equal(f.route(),'/artists/7');f.nav.forward();assert.equal(f.route(),'/albums');f.nav.forward();assert.equal(f.route(),'/artists/8')
})
test('replace preserves the physical slot, full path differentiates IDs and query, and new visits truncate the forward branch',()=>{
  const f=setup();f.visit('/albums/a');f.visit('/albums/b');f.visit('/info?id=1');f.visit('/credits?id=1',true);f.visit('/info?id=2')
  f.nav.back();assert.equal(f.route(),'/credits?id=1');f.nav.back();assert.equal(f.route(),'/albums/b');f.visit('/albums/a');f.nav.back();assert.equal(f.route(),'/albums/b');f.nav.back();assert.equal(f.route(),'/home');f.nav.forward();assert.equal(f.route(),'/albums/b');f.nav.forward();assert.equal(f.route(),'/albums/a');f.nav.forward();assert.equal(f.route(),'/albums/a')
  assert.deepEqual(f.stack,['/home','/albums/a','/albums/b','/albums/a'])
})
test('unknown pre-mount history is traversed one step, rejected navigation does not add records, disposal restores adapters',()=>{
  const f=setup(['/old','/home','/forward'],1);f.nav.back();assert.equal(f.route(),'/old');f.nav.forward();assert.equal(f.route(),'/home');f.nav.forward();assert.equal(f.route(),'/forward')
  f.native(-1,true);assert.equal(f.route(),'/forward');f.fail('/failed');f.nav.back();assert.equal(f.route(),'/home');f.visit('/new');f.nav.forward();assert.equal(f.route(),'/new')
  f.nav.dispose();assert.equal(f.history.push,f.originalPush);assert.equal(f.history.replace,f.originalReplace);assert.equal(f.listeners.size,0);assert.equal(f.after.size,0)
  const other=setup(['/downloads'],0,true);other.nav.back();other.nav.forward();assert.deepEqual(other.moves,[]);other.visit('/queue');other.nav.back();assert.equal(other.route(),'/downloads');other.nav.back();assert.deepEqual(other.moves,[-1])
})
test('application shell owns history lifecycle and both arrows use it',()=>{
  const app=readFileSync(new URL('../frontend/src/app/App.vue',import.meta.url),'utf8'),header=readFileSync(new URL('../frontend/src/app/shell/ShellHeader.vue',import.meta.url),'utf8')
  assert.match(app,/createNavigationHistory\(router,\{bounded:offline\}\)/);assert.match(app,/onUnmounted\(navigationHistory.dispose\)/)
  assert.match(header,/@click="navigationHistory.back\(\)"/);assert.match(header,/@click="navigationHistory.forward\(\)"/)
})
