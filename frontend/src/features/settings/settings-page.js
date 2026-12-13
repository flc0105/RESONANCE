import {ref,onMounted} from 'vue'
import {api} from '../../core/http/api'

// Save and confirm use the same snapshot, including a pending scan request.
export function useSettingsPage({l,player}){
const cfg=ref(null),busy=ref(false);const savedArtistRules=ref(null);onMounted(async()=>{try{cfg.value=await api('/settings');savedArtistRules.value=JSON.parse(JSON.stringify(cfg.value.artist_rules))}catch(e){l.fail(e)}});const mergePlan=ref(null),mergeChoices=ref({}),pendingSettings=ref(null),pendingScan=ref(false);
async function save(scan=false,confirmation=null){busy.value=true;try{const data=confirmation?{...pendingSettings.value,artist_merge:confirmation}:JSON.parse(JSON.stringify(cfg.value));const result=await api('/settings','PUT',data);if(result.merge_plan){pendingSettings.value=data;pendingScan.value=scan;mergePlan.value=result.merge_plan;mergeChoices.value={};return}cfg.value=result;savedArtistRules.value=JSON.parse(JSON.stringify(result.artist_rules));mergePlan.value=null;pendingSettings.value=null;await l.refresh();await player.loadStreamingSettings();l.notify('设置已保存');if(scan)await l.start()}catch(e){l.fail(e)}finally{busy.value=false}}
function confirmArtistMerge(){return save(pendingScan.value,{signature:mergePlan.value.signature,choices:mergeChoices.value})}
function cancelArtistMerge(){if(savedArtistRules.value)cfg.value.artist_rules=JSON.parse(JSON.stringify(savedArtistRules.value));mergePlan.value=null;pendingSettings.value=null;mergeChoices.value={}}


const invalidOpen=ref(false)
function savedRoot(root){return l.stats.roots.find(r=>r.path===root.path)}
async function scanRoot(root){const saved=savedRoot(root);if(!saved||busy.value||l.scan.running)return;try{await l.start(false,{root:saved.id})}catch(e){l.fail(e)}}

const lyricOptions=[{value:'sidecar',label:'同目录优先'},{value:'directory',label:'独立目录优先'}]
const coverOptions=[{value:'directory',label:'目录封面优先（默认）'},{value:'embedded',label:'音频内嵌封面优先'}]
const themes=[{value:'dark',label:'Dark'},{value:'light',label:'Light'},{value:'system',label:'System'}]

return {cfg,busy,mergePlan,mergeChoices,save,confirmArtistMerge,cancelArtistMerge,invalidOpen,savedRoot,scanRoot,lyricOptions,coverOptions,themes}
}
