import {ref,watch} from 'vue'
import {api} from '../../core/http/api.js'

// The page owns the draft and route guard; the dialog may mount and unmount independently.
export function useArtistAliases({route,router,l,artist,listLink,isDisposed}){
const aliasOpen=ref(false),aliasDraft=ref([]),aliasInput=ref(''),aliasBusy=ref(false),aliasError=ref(''),aliasMerges=ref([]),aliasMergePlan=ref(null),aliasChoices=ref({})
watch(()=>route.params.id,()=>{aliasOpen.value=false;aliasError.value='';aliasInput.value='';aliasDraft.value=[];aliasMerges.value=[];aliasMergePlan.value=null;aliasChoices.value={}})
function artistAction(key,select){
  if(key!=='aliases')return select(key)
  aliasDraft.value=[...(artist.value?.aliases||[])];aliasInput.value='';aliasError.value='';aliasMerges.value=[];aliasMergePlan.value=null;aliasChoices.value={};aliasOpen.value=true
}
function addAlias(){
  const value=aliasInput.value.trim()
  if(!value||value===artist.value?.name||aliasDraft.value.includes(value))return
  aliasDraft.value.push(value);aliasInput.value='';aliasError.value='';aliasMerges.value=[];aliasMergePlan.value=null;aliasChoices.value={}
}
function removeAlias(i){aliasDraft.value.splice(i,1);aliasMerges.value=[];aliasMergePlan.value=null;aliasChoices.value={};aliasError.value=''}
async function saveAliases(){
  if(aliasBusy.value||l.scan?.running||!artist.value)return
  const id=artist.value.id
  if(aliasInput.value.trim()){
    const value=aliasInput.value.trim()
    if(value===artist.value.name){aliasError.value='别名不能与艺术家名称相同';return}
    addAlias()
  }
  aliasBusy.value=true;aliasError.value=''
  try{
    const data={aliases:[...aliasDraft.value]}
    if(aliasMergePlan.value)data.confirmed_merges={signature:aliasMergePlan.value.signature,choices:aliasChoices.value}
    const result=await api('/artists/'+encodeURIComponent(id)+'/aliases','PUT',data)
    if(result.merge_required){
      if(!isDisposed()&&String(route.params.id)===String(id)&&artist.value?.id===id){aliasMerges.value=result.merge_required;aliasMergePlan.value=result.merge_plan;aliasChoices.value={}}
      return
    }
    if(!isDisposed()&&String(route.params.id)===String(id)&&artist.value?.id===id){
      artist.value.aliases=result.aliases;aliasOpen.value=false;aliasMerges.value=[];aliasMergePlan.value=null;aliasChoices.value={}
      if(!result.active)await router.replace(listLink.value)
    }
    l.notify('别名已保存')
    try{await l.refresh()}catch(e){l.revision++;l.fail(e)}
  }catch(e){if(!isDisposed()&&artist.value?.id===id)aliasError.value=e.message}
  finally{aliasBusy.value=false}
}
return {aliasOpen,aliasDraft,aliasInput,aliasBusy,aliasError,aliasMerges,aliasMergePlan,aliasChoices,artistAction,addAlias,removeAlias,saveAliases}
}
