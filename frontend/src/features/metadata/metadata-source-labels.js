// Source identities remain readable without any extension installed.
export function normalizeMetadataSources(value){
  const providers=Array.isArray(value)?value:Array.isArray(value?.providers)?value.providers:[]
  const fieldProviders=value&&typeof value==='object'&&!Array.isArray(value)&&value.fieldProviders&&typeof value.fieldProviders==='object'&&!Array.isArray(value.fieldProviders)?value.fieldProviders:{}
  return {providers,fieldProviders}
}
export function metadataSourceLabel(value,options=[]){
  if(!value)return ''
  const local={manual:'手动',custom:'自定义',tag:'标签'}
  return normalizeMetadataSources(options).providers.find(p=>p.value===value)?.label||(Object.hasOwn(local,value)?local[value]:value)
}
