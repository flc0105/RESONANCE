import test from 'node:test'
import {chartLayout} from '../../../frontend/src/extensions/spectrogram/chart.js'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {Mount} from '../../../frontend/src/extensions/extension-contracts.js'
import {loadExtensions,registeredActions} from '../../../frontend/src/extensions/registry.js'
import {extensionEntries} from '../fixtures/extension-fixture.mjs'
await loadExtensions(await extensionEntries())
const read=path=>readFile(new URL('../../../frontend/src/'+path,import.meta.url),'utf8')
const measureText=(label,size)=>label.length*size*.7
const layout=(facts,width,zoomed,height)=>chartLayout(facts,width,zoomed,measureText,height)
const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return {promise,resolve,reject}}

test('only the selected available FLAC in the file directory receives the action',async()=>{
  const ids=['spectrogram','flac_manager','audio_integrity'],track={id:'T',codec:'FLAC',available:1}
  const ctx={trackId:'T',track}
  assert.equal(registeredActions(ids,Mount.FILE_ACTIONS,ctx).length,1)
  assert.deepEqual(registeredActions([],Mount.FILE_ACTIONS,ctx),[])
  for(const invalid of [{},{track:{...track,codec:'AAC'}},{track:{...track,available:0}}])assert.deepEqual(registeredActions(ids,Mount.FILE_ACTIONS,invalid),[])
  for(const mount of [Mount.TRACK_ACTIONS,Mount.FOLDER_ACTIONS,Mount.ALBUM_ACTIONS])assert.deepEqual(registeredActions(['spectrogram'],mount,ctx),[])
  const source=(await read('features/folders/folder-menu.js')).replace(/^import .*\n/gm,'').replace('export function','function')
  const opened=[],extensions={actions:(mount,context)=>registeredActions(ids,mount,context),open:(...args)=>opened.push(args)}
  const useFolderMenu=new Function('ref','computed','onMounted','Mount',source+'\nreturn useFolderMenu')(ref,computed,()=>{},Mount)
  const state=useFolderMenu({extensions,l:{stats:{libraries:[]}}})
  state.menu.value={library_id:'R',path:'dir/T.flac',track}
  assert.equal(state.primaryActions.value[0].extensionId,'flac_manager')
  const [action]=state.fileExtensionActions.value
  assert.equal(action.extensionId,'spectrogram');state.fileExtensionAction(action)
  assert.equal(state.menu.value,null);assert.deepEqual(opened,[[action,ctx]])
  state.menu.value={library_id:'R',path:'dir',name:'dir',directory:true}
  assert.deepEqual(state.fileExtensionActions.value,[])
  state.extensionAction(state.folderExtensionActions.value.find(a=>a.extensionId==='audio_integrity'))
  assert.deepEqual(opened[1][1],{library_id:'R',path:'dir',name:'dir'})
  const view=await read('features/folders/FoldersView.vue')
  assert.match(view,/v-for="a in fileExtensionActions"[^>]+@click="fileExtensionAction\(a\)"/)
})

async function dialogFixture(){
  const source=(await read('extensions/spectrogram/SpectrogramDialog.vue')).match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  const calls=[],released=[],created=[];let mount,dispose
  const deps={ref,computed,chartLayout,createChartTextMeasurer:()=>measureText,useId:()=>'test',ResizeObserver:class{observe(){}disconnect(){}},window:{innerHeight:1000,addEventListener(){},removeEventListener(){}},defineProps:()=>({context:{trackId:'T',track:{id:'T'}}}),ID:'spectrogram',onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,
    dispatch:(...args)=>{const d=deferred();calls.push({...d,args});return d.promise},URL:{createObjectURL:blob=>{created.push(blob);return 'blob:'+created.length},revokeObjectURL:url=>released.push(url)}}
  const state=new Function(...Object.keys(deps),source+'\nreturn {result,channel,busy,error,image,load,choose,channelOptions}')(...Object.values(deps))
  return {state,calls,released,created,mount:()=>mount(),dispose:()=>dispose()}
}
const data=channel=>({trackId:'T',name:'T.flac',channel,channels:2,rate:96000,bits:24,duration:1,width:1200,height:1025,minDb:-120,fft:2048,palette:['#000000','#ffffff'],png:'AA=='})
test('dialog loads selected source, changes channel, releases images and ignores closed requests',async()=>{
  const {state,calls,released,created,mount,dispose}=await dialogFixture()
  const first=mount();assert.deepEqual(calls[0].args.slice(0,3),['spectrogram','spectrogram.read',{trackId:'T',channel:0}]);assert.equal(state.busy.value,true)
  calls[0].resolve(data(0));await first
  assert.equal(state.image.value,'blob:1');assert.equal(state.result.value.png,undefined);assert.equal(created[0].type,'image/png')
  assert.deepEqual(state.channelOptions.value,[{value:0,label:'Left (L)'},{value:1,label:'Right (R)'}])
  state.choose(1);assert.deepEqual(released,['blob:1']);assert.equal(state.image.value,'');assert.equal(calls[1].args[2].channel,1)
  state.choose(0);assert.equal(calls.length,2)
  dispose();assert.equal(calls[1].args[3].aborted,true);calls[1].resolve(data(1));await Promise.resolve();await Promise.resolve();assert.equal(created.length,1)
})
test('failed analysis can retry without retaining an image',async()=>{
  const {state,calls,released,mount,dispose}=await dialogFixture()
  const first=mount();calls[0].reject(new Error('busy'));await first;assert.equal(state.error.value,'busy');assert.equal(state.busy.value,false)
  const retry=state.load();calls[1].resolve(data(0));await retry;assert.equal(state.error.value,'');assert.equal(state.image.value,'blob:1');dispose();assert.deepEqual(released,['blob:1'])
})

test('responsive rulers retain Nyquist, whole seconds, 10 dB and native image dimensions',()=>{
  const facts={...data(0),duration:233.4}
  const desktop=layout(facts,1170,false)
  assert.equal(desktop.frequencies.at(-1).label,'48 kHz')
  assert.equal(desktop.frequencies[1].label,'5 kHz')
  assert.equal(desktop.times[1].label,'0:20')
  assert.equal(desktop.times.at(-1).label,'3:53')
  assert.equal(desktop.levels.length,13)
  assert.ok(layout(facts,1170,false,499).height<=499)
  assert.equal(desktop.levels[1].label,'-10 dB')
  const mobile=layout({...facts,rate:44100},280,false)
  assert.equal(mobile.width,280)
  assert.equal(mobile.frequencies.at(-1).label,'22 kHz')
  assert.ok(mobile.times.length<desktop.times.length)
  const native=layout(facts,280,true)
  assert.equal(native.plotWidth,1200);assert.equal(native.plotHeight,1025)
  assert.equal(layout({...facts,duration:.03},1170,false).times.at(-1).label,'0:00.030')
})


test('Spek-style frequency rulers retain exact Nyquist positions and adapt to plot height',()=>{
  const facts={...data(0),duration:233.4}
  for(const [rate,step,top] of [[44100,2000,'22 kHz'],[48000,2000,'24 kHz'],[88200,5000,'44 kHz'],[96000,5000,'48 kHz'],[176400,10000,'88 kHz'],[192000,10000,'96 kHz']]){
    const desktop=layout({...facts,rate},1170,false,650)
    assert.equal(desktop.frequencies[1].value,step)
    assert.equal(desktop.frequencies.at(-1).label,top)
    assert.equal(desktop.frequencies.at(-1).value,rate/2)
    assert.equal(desktop.frequencies.at(-1).position,desktop.plotHeight)
    assert.equal(new Set(desktop.frequencies.map(t=>t.label)).size,desktop.frequencies.length)
    assert.ok(desktop.frequencies.slice(1).every((t,i)=>t.position-desktop.frequencies[i].position>=18))
  }
  const narrow=layout({...facts,rate:44100},260,false,260)
  assert.ok(narrow.frequencies.length<layout({...facts,rate:44100},1170,false,650).frequencies.length)
  assert.equal(narrow.frequencies.at(-1).value,22050)
})

test('axis gutters follow measured label widths, including wide fonts and fractional low-rate labels',()=>{
  const facts={...data(0),duration:233.4}
  const wide=(label,size)=>label.length*size*.9
  for(const rate of [8000,11025,44100,48000,96000,192000])for(const [width,height,zoomed] of [[260,260,false],[1170,650,false],[260,260,true]]){
    const chart=chartLayout({...facts,rate},width,zoomed,wide,height)
    for(const t of chart.frequencies)assert.ok(chart.left-9-wide(t.label,chart.fontSize)>=8)
    for(const t of chart.levels)assert.ok(chart.barX+chart.barWidth+7+wide(t.label,chart.fontSize)<=chart.width-8)
    for(const t of chart.times){
      const x=chart.left+t.position,half=wide(t.label,chart.fontSize)/2
      assert.ok(x-half>=0&&x+half<=chart.width)
    }
    assert.ok(chart.plotWidth>0)
    if(zoomed){assert.equal(chart.plotWidth,facts.width);assert.equal(chart.plotHeight,facts.height)}
  }
})
