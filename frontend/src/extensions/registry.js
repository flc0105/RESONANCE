// Explicit lightweight declarations; a rejected module is isolated from the rest.
const loaders={
  demo:()=>import('./demo/index.js'),
  integrity:()=>import('./integrity/index.js'),
  mora:()=>import('./mora/index.js'),
  'apple-artist-artwork':()=>import('./apple-artist-artwork/index.js'),
  qobuz:()=>import('./qobuz/index.js'),
  organizer:()=>import('./organizer/index.js'),
  'metadata-manager':()=>import('./metadata-manager/index.js'),
  'online-lyrics':()=>import('./online-lyrics/index.js'),
  'flac-manager':()=>import('./flac-manager/index.js')
}
export async function readExtensionDeclarations(entries){
  const results=await Promise.all(Object.entries(entries).map(async ([id,load])=>{
    try{
      const extension=(await load()).default
      if(extension?.id!==id||typeof extension.name!=='string'||!Array.isArray(extension.actions||[])||!Array.isArray(extension.pages||[]))throw new Error('Invalid extension declaration')
      if(!(extension.actions||[]).every(a=>a&&typeof a.id==='string'&&typeof a.mount==='string'&&(a.when===undefined||typeof a.when==='function')&&(typeof a.execute==='function'||typeof a.component==='function'||typeof a.page==='string'))||
        !(extension.pages||[]).every(p=>p&&typeof p.id==='string'&&typeof p.component==='function'&&(p.path===undefined||typeof p.path==='string')))throw new Error('Invalid extension declaration')
      return {extension}
    }catch(e){return {id,error:e?.message||String(e)}}
  }))
  return {extensions:results.filter(r=>r.extension).map(r=>r.extension),errors:Object.fromEntries(results.filter(r=>!r.extension).map(r=>[r.id,r.error]))}
}
let extensions=[],errors={},loading
export function loadExtensions(){
  return loading??=(readExtensionDeclarations(loaders).then(result=>{extensions=result.extensions;errors=result.errors}))
}
export function extensionLoadError(id){return Object.hasOwn(errors,id)?errors[id]:''}

export function extensionName(id){return extensions.find(extension=>extension.id===id)?.name||id}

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
