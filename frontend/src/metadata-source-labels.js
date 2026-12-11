// Source identities are durable; optional source descriptors provide display names.
export function sourceLabelsFrom(manifests){
  return Object.fromEntries(manifests.filter(p=>p?.id&&p.label).map(p=>[p.id,p.presentation?.sourceLabel||p.label]))
}
// Vite loads optional preset data at build time, without loading any extension code.
// The same helper also runs outside Vite in the Node tests.
const labels=(()=>{try{return sourceLabelsFrom(Object.values(import.meta.glob('../../backend/extensions/catalog/presets/*.json',{eager:true,import:'default'})))}catch(e){if(typeof import.meta.glob!=='function'&&e instanceof TypeError)return {};throw e}})()
export function metadataSourceLabel(value,options=[]){
  if(!value)return ''
  const local={manual:'手动',custom:'自定义',tag:'标签'}
  return options.find(p=>p.value===value)?.label||(Object.hasOwn(local,value)?local[value]:Object.hasOwn(labels,value)?labels[value]:value)
}
