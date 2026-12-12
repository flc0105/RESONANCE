// The manifest owns registration identity; index.js contributes executable UI only.
export async function readExtensionDeclarations(entries,manifests){
  const specs=Object.entries(manifests)
  const results=await Promise.all(specs.map(async ([path,spec])=>{
    const id=path.split('/').at(-2),{name,order=100}=spec||{}
    try{
      if(typeof id!=='string'||!/^[a-z][a-z0-9_]*$/.test(id)||spec?.id!==id||typeof name!=='string'||!name.trim()||!Number.isInteger(order)||Object.keys(spec).some(k=>!['id','name','order'].includes(k)))throw new Error('Invalid extension declaration')
      if(specs.filter(([other])=>other.split('/').at(-2)===id).length!==1)throw new Error('Duplicate extension identity')
      const load=entries[`./${id}/index.js`]
      if(!load)throw new Error('Extension entry unavailable')
      const module=await load()
      if(module.ID!==id||module.NAME!==name)throw new Error('Extension entry identity mismatch')
      const contribution=module.default
      if(!contribution||!Array.isArray(contribution.actions||[])||!Array.isArray(contribution.pages||[]))throw new Error('Invalid extension declaration')
      if(!(contribution.actions||[]).every(a=>a&&typeof a.id==='string'&&typeof a.mount==='string'&&(a.when===undefined||typeof a.when==='function')&&(typeof a.execute==='function'||typeof a.component==='function'||typeof a.page==='string'))||
        !(contribution.pages||[]).every(p=>p&&typeof p.id==='string'&&typeof p.component==='function'&&(p.path===undefined||typeof p.path==='string')))throw new Error('Invalid extension declaration')
      return {extension:{...contribution,id,name,order}}
    }catch(e){return {id,error:e?.message||String(e)}}
  }))
  return {extensions:results.filter(r=>r.extension).map(r=>r.extension).sort((a,b)=>a.order-b.order||(a.id<b.id?-1:a.id>b.id?1:0)),errors:Object.fromEntries(results.filter(r=>!r.extension).map(r=>[r.id,r.error])),names:Object.fromEntries(specs.filter(([path,spec])=>spec?.id===path.split('/').at(-2)&&typeof spec.name==='string'&&spec.name.trim()).map(([,spec])=>[spec.id,spec.name]))}
}
let extensions=[],errors={},names={},loading
export function loadExtensions({entries=import.meta.glob('./*/index.js'),manifests=import.meta.glob('../../../backend/extensions/*/extension.json',{eager:true,import:'default'})}={}){
  return loading??=(readExtensionDeclarations(entries,manifests).then(result=>{extensions=result.extensions;errors=result.errors;names=result.names}))
}
export function extensionLoadError(id){return Object.hasOwn(errors,id)?errors[id]:''}

export function extensionName(id){return Object.hasOwn(names,id)?names[id]:id}

export function registeredActions(availableIds,mount,context){
  return extensions.filter(extension=>availableIds.includes(extension.id))
    .flatMap(extension=>(extension.actions||[]).filter(action=>action.mount===mount&&(context===undefined||!action.when||action.when(context)))
      .map(action=>({...action,extensionId:extension.id,key:`${extension.id}:${action.id}`})))
    .sort((a,b)=>Number(b.placement==='primary')-Number(a.placement==='primary'))
}
export function registeredPages(availableIds){
  return extensions.filter(extension=>availableIds.includes(extension.id))
    .flatMap(extension=>(extension.pages||[]).map(page=>({...page,extensionId:extension.id,
      path:page.path||`/extensions/${extension.id}/${page.id}`})))
}
// Only declared, required string context keys cross the navigation boundary.
export function pageContext(page,source){
  if(page.context)return page.context(source)
  const context={}
  for(const key of page.contextKeys||[]){
    if(typeof source?.[key]!=='string'||!source[key].trim())return null
    context[key]=source[key]
  }
  return context
}

export function explicitPageRoutes(){
  return extensions.flatMap(extension=>(extension.pages||[]).filter(page=>page.path).map(page=>({
    path:page.path,name:`extension-page:${extension.id}:${page.id}`,meta:{extensionPage:true},component:()=>import('./ExtensionPage.vue')
  })))
}
