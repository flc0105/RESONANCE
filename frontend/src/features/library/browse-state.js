// Only presentation preferences are persisted; classification values always come from the library.
const KEY='resonance.browse.fields'
export function selectableBrowseFields(catalog){
 return catalog?catalog.fields.filter(field=>field.selectable):[]
}
export function selectedBrowseFields(catalog,preferred){
 const known=new Set(selectableBrowseFields(catalog).map(f=>f.id))
 const selected=Array.isArray(preferred)?[...new Set(preferred.filter(id=>known.has(id)))]:[]
 return selected.length?selected:catalog.defaults.filter(id=>known.has(id))
}
export function readBrowseFields(storage){try{return JSON.parse(storage.getItem(KEY))}catch{return null}}
export function saveBrowseFields(storage,ids){try{storage.setItem(KEY,JSON.stringify(ids));return true}catch{return false}}
export function browseValues(rows,search,sort,scope){
 const q=search.trim().normalize('NFC').toLocaleLowerCase()
 const compare=(a,b)=>a.value.localeCompare(b.value,undefined,{numeric:true,sensitivity:'base'})||a.value.localeCompare(b.value)
 return rows.filter(row=>row.value.normalize('NFC').toLocaleLowerCase().includes(q)).sort((a,b)=>sort==='count'?b[scope]-a[scope]||compare(a,b):compare(a,b))
}
export function browseLocation(field,value=null,scope=null){return {path:'/browse',query:{field,...(value===null?{}:{value}),...(scope?{scope}:{})}}}
export function creditBrowseField(navigation,role){
 if(!navigation)return null
 return Object.hasOwn(navigation.roles,role)?navigation.roles[role]:navigation.prefix+role
}
export function browseScope(field){return field?.unit}
