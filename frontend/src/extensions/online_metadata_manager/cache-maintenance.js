import {computed,reactive,ref,watch} from 'vue'
import {MetadataAction} from '../shared/catalog/contracts.js'

export const productKey=r=>JSON.stringify([r.provider,r.ref])
export const cacheTotals=rows=>rows.reduce((total,r)=>({products:total.products+1,snapshots:total.snapshots+r.snapshots.length,bytes:total.bytes+r.bytes}),{products:0,snapshots:0,bytes:0})

export function useCacheMaintenance(call,alive,afterClean){
  const rows=ref([]),unverified=ref([]),loaded=ref(false),loading=ref(false),cleaning=ref(false),error=ref(''),notice=ref('')
  const keyword=ref(''),provider=ref(''),page=ref(0),pageSize=25,selected=ref([]),expanded=ref([]),pending=ref([])
  const busy=computed(()=>loading.value||cleaning.value||pending.value.length>0)
  const providerOptions=computed(()=>[{value:'',label:'全部来源'},...Array.from(new Map(rows.value.map(r=>[r.provider,r.label])),([value,label])=>({value,label}))])
  const filtered=computed(()=>rows.value.filter(r=>(!provider.value||r.provider===provider.value)&&[r.title,r.artist,r.ref,r.label].join(' ').toLocaleLowerCase().includes(keyword.value.trim().toLocaleLowerCase())))
  const pages=computed(()=>Math.max(1,Math.ceil(filtered.value.length/pageSize)))
  const shown=computed(()=>filtered.value.slice(page.value*pageSize,(page.value+1)*pageSize))
  const chosen=computed(()=>rows.value.filter(r=>selected.value.includes(productKey(r))))
  const hiddenCount=computed(()=>chosen.value.filter(r=>!filtered.value.includes(r)).length)
  const pageAll=computed(()=>shown.value.length>0&&shown.value.every(r=>selected.value.includes(productKey(r))))
  const pageMixed=computed(()=>!pageAll.value&&shown.value.some(r=>selected.value.includes(productKey(r))))
  const totals=computed(()=>cacheTotals(rows.value)),chosenTotals=computed(()=>cacheTotals(chosen.value)),pendingTotals=computed(()=>cacheTotals(pending.value))
  watch([keyword,provider],()=>{page.value=0})
  watch(pages,n=>{page.value=Math.min(page.value,n-1)})
  function toggle(items,checked){const next=new Set(selected.value),allowed=new Set(rows.value.map(productKey));for(const r of items){const key=productKey(r);if(checked&&allowed.has(key))next.add(key);else next.delete(key)}selected.value=[...next]}
  function expand(r){const key=productKey(r);expanded.value=expanded.value.includes(key)?expanded.value.filter(k=>k!==key):[...expanded.value,key]}
  async function reload(){
    if(loading.value||!alive())return
    loading.value=true;error.value=''
    try{const data=await call(MetadataAction.CACHE_LIST);if(!alive())return
      const signatures=new Map(rows.value.map(r=>[productKey(r),r.signature])),next=new Map(data.products.map(r=>[productKey(r),r.signature]))
      selected.value=selected.value.filter(k=>next.has(k)&&signatures.get(k)===next.get(k))
      expanded.value=expanded.value.filter(k=>next.has(k));rows.value=data.products;unverified.value=data.unverified;loaded.value=true
      if(!providerOptions.value.some(p=>p.value===provider.value))provider.value=''
    }catch(e){if(alive()){error.value=e.message;loaded.value=false}}
    finally{if(alive())loading.value=false}
  }
  function preview(){if(!busy.value&&loaded.value&&chosen.value.length){error.value='';pending.value=chosen.value.slice()}}
  function cancel(){if(!cleaning.value)pending.value=[]}
  async function clean(){
    if(cleaning.value||!pending.value.length||!alive())return
    cleaning.value=true;notice.value='';error.value=''
    try{
      const result=await call(MetadataAction.CACHE_CLEAN,{products:pending.value.map(({provider,ref,signature})=>({provider,ref,signature}))})
      if(!alive())return
      const removed=new Set(pending.value.map(productKey));rows.value=rows.value.filter(r=>!removed.has(productKey(r)));selected.value=selected.value.filter(k=>!removed.has(k));pending.value=[]
      notice.value=result
      await reload();if(alive())await afterClean()
    }catch(e){if(alive()){pending.value=[];await reload();error.value=e.message}}
    finally{if(alive())cleaning.value=false}
  }
  return reactive({rows,unverified,loaded,loading,cleaning,error,notice,keyword,provider,page,pageSize,selected,expanded,pending,busy,providerOptions,filtered,pages,shown,chosen,hiddenCount,pageAll,pageMixed,totals,chosenTotals,pendingTotals,toggle,expand,reload,preview,cancel,clean})
}
