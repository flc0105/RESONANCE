// Source identities remain readable without any extension installed.
export function metadataSourceLabel(value,options=[]){
  if(!value)return ''
  const local={manual:'手动',custom:'自定义',tag:'标签'}
  return options.find(p=>p.value===value)?.label||(Object.hasOwn(local,value)?local[value]:value)
}
