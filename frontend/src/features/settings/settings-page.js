import {ref,computed,onMounted} from 'vue'
import {api} from '../../core/http/api'

const sections=['libraries','lyrics','artwork','streaming','artist_rules']
const copy=value=>JSON.parse(JSON.stringify(value))
const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b)

export function settingsVisibility({online,draftMode,player,cacheSettings}){
  const browser=draftMode==='browser'&&player.playbackTarget==='browser'
  return {server:online,fade:browser&&!!player.fadeControl,quality:browser&&!!player.qualityControl,cache:!!cacheSettings}
}

export function useSettingsPage({l,player,online}){
  const cfg=ref(null),saved=ref(null),busy=ref(false),mergePlan=ref(null),mergeChoices=ref({})
  let pending=null
  const pendingScan=ref([])
  const serverLocked=computed(()=>!online||!cfg.value||busy.value||!!mergePlan.value||l.scan.running)
  const dirty=section=>!!saved.value&&!equal(cfg.value[section],saved.value[section])
  const canSave=section=>!serverLocked.value&&dirty(section)
  onMounted(async()=>{if(!online)return;try{const result=await api('/settings');cfg.value=copy(result);saved.value=copy(result)}catch(e){l.fail(e)}})
  function clearMerge(){pending=null;mergePlan.value=null;mergeChoices.value={}}
  async function submit(section,value,confirmation=null,scanNew=false){
    busy.value=true
    try{
      const result=section==='libraries'?await l.saveLibraries(value):await api('/settings','PATCH',{[section]:value,...(confirmation?{artist_merge:confirmation}:{})})
      if(result.merge_plan){pending={section,value};mergePlan.value=result.merge_plan;mergeChoices.value={};return true}
      // Preserve unrelated drafts, including changes made while this request was in flight.
      for(const key of sections){
        if(key===section||!dirty(key))cfg.value[key]=copy(result[key])
        saved.value[key]=copy(result[key])
      }
      clearMerge();l.notify('设置已保存')
      if(section==='libraries'){
        pendingScan.value=scanNew?result.new_library_ids:[]
        try{if(pendingScan.value.length){await l.start(false,{library_ids:pendingScan.value});pendingScan.value=[]}}catch(e){l.fail(e)}
      }
      try{
        if(section==='libraries'||section==='artist_rules')await l.refresh()
        if(section==='streaming')await player.refreshPreferences()
        if(section==='artwork')await l.start()
      }catch(e){l.fail(e)}
      return true
    }catch(e){l.fail(e);if(section==='libraries')try{await l.refresh()}catch(refreshError){l.fail(refreshError)}return false}finally{busy.value=false}
  }
  async function save(section,scanNew=false){
    if(section==='libraries'&&scanNew&&!serverLocked.value&&!dirty(section)&&pendingScan.value.length){
      busy.value=true;try{await l.start(false,{library_ids:pendingScan.value});pendingScan.value=[];return true}catch(e){l.fail(e);return false}finally{busy.value=false}
    }
    if(!sections.includes(section)||section==='artist_rules'||!canSave(section))return false
    return submit(section,copy(cfg.value[section]),null,scanNew)
  }
  const canScanNew=computed(()=>!serverLocked.value&&(!dirty('libraries')&&pendingScan.value.length>0||canSave('libraries')&&cfg.value.libraries.some(r=>r.enabled&&r.path.trim()&&!saved.value.libraries.some(old=>old.path===r.path))))
  function saveArtistRules(rules){if(serverLocked.value)return false;return submit('artist_rules',copy(rules))}
  function confirmArtistMerge(){if(!pending||busy.value||l.scan.running)return false;return submit(pending.section,pending.value,{signature:mergePlan.value.signature,choices:copy(mergeChoices.value)})}
  function cancelArtistMerge(){if(!busy.value)clearMerge()}
  const invalidOpen=ref(false)
  function savedLibrary(library){return l.stats.libraries.find(r=>r.path===library.path)}
  function canScanLibrary(library){return !serverLocked.value&&library.enabled&&!!savedLibrary(library)}
  async function runScan(force,scope){if(serverLocked.value)return;busy.value=true;try{await l.start(force,scope)}catch(e){l.fail(e)}finally{busy.value=false}}
  function scanLibrary(library){if(canScanLibrary(library))return runScan(false,{library_id:savedLibrary(library).id})}
  function scanAll(force=false){return runScan(force,{})}
  const lyricOptions=[{value:'sidecar',label:'同目录优先'},{value:'directory',label:'独立目录优先'}]
  const coverOptions=[{value:'directory',label:'目录封面优先（默认）'},{value:'embedded',label:'音频内嵌封面优先'}]
  const themes=[{value:'dark',label:'Dark'},{value:'light',label:'Light'},{value:'system',label:'System'}]
  return {cfg,busy,serverLocked,canSave,canScanNew,mergePlan,mergeChoices,save,saveArtistRules,confirmArtistMerge,cancelArtistMerge,invalidOpen,savedLibrary,canScanLibrary,scanLibrary,scanAll,lyricOptions,coverOptions,themes}
}
