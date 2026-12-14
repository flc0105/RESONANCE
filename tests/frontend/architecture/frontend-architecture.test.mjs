import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile,readdir,stat} from 'node:fs/promises'
import {resolve,dirname,relative,join} from 'node:path'
import {fileURLToPath} from 'node:url'

const src=fileURLToPath(new URL('../../../frontend/src/',import.meta.url))
const hostFiles=new Set(['ExtensionHost.vue','ExtensionPage.vue','ExtensionSettings.vue','dispatch.js','extension-contracts.js','host.js','registry.js'])
async function files(dir){
 const out=[]
 for(const entry of await readdir(dir,{withFileTypes:true})){
  const path=join(dir,entry.name)
  if(entry.isDirectory())out.push(...await files(path))
  else if(/\.(js|vue|mjs|css)$/.test(entry.name))out.push(path)
 }
 return out
}
// Static literal ES module imports (including lazy routes), not arbitrary string contents.
async function dependencies(file){
 const text=await readFile(file,'utf8')
 const specs=[...text.matchAll(/(?:\bfrom\s*|\bimport\s*(?:\(\s*)?)['"](\.[^'"\n]+)['"]/g)].map(m=>m[1])
 const deps=[]
 for(const spec of specs){
  const target=resolve(dirname(file),spec.split('?')[0])
  let found
  for(const choice of [target,target+'.js',target+'.vue',target+'.mjs',join(target,'index.js')]){
   try{if((await stat(choice)).isFile()){found=choice;break}}catch{}
  }
  assert.ok(found,`${relative(src,file)}: unresolved ${spec}`)
  deps.push(relative(src,found).split('\\').join('/'))
 }
 return deps
}

test('frontend entry has only app, core, shared, features and extension layers; all relative module imports resolve',async()=>{
 const names=(await readdir(src)).sort()
 assert.deepEqual(names,['app','core','extensions','features','main.js','shared'])
 for(const file of await files(src))await dependencies(file)
})

test('shared UI/styles and core infrastructure do not import application, feature or extension implementations',async()=>{
 for(const layer of ['shared','core'])for(const file of await files(join(src,layer)))for(const dep of await dependencies(file)){
  assert.ok(dep.startsWith('shared/')||dep.startsWith('core/'),`${relative(src,file)} -> ${dep}`)
 }
})

test('standard frontend imports only the generic extension host, never optional plugin or provider implementations',async()=>{
 for(const file of await files(src)){
  if(relative(src,file).split('\\').join('/').startsWith('extensions/'))continue
  for(const dep of await dependencies(file)){
   if(dep.startsWith('extensions/'))assert.ok(hostFiles.has(dep.slice('extensions/'.length)),`${relative(src,file)} -> ${dep}`)
   // The offline implementation is optional. The entry alone integrates it.
   if(dep.startsWith('features/offline/')&&!relative(src,file).split('\\').join('/').startsWith('features/offline/'))assert.equal(relative(src,file),'main.js')
  }
 }
})
