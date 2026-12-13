import {remapShuffle} from './queue-order.js'
import {currentTrack,upNextIndices} from './queue-state.js'

export const RANDOM_BATCH=100, RANDOM_LOW=20, RANDOM_HISTORY=100
export function clearRollingQueue(s){s.rollingSelection=null;s.rollingTotal=0;s.rollingRecent=[]}
export function rememberRandom(s,id){if(s.rollingSelection&&id)s.rollingRecent=[...s.rollingRecent.filter(t=>t!==id),id].slice(-RANDOM_HISTORY)}
export function trimRandomHistory(s){
 if(!s.rollingSelection||s.shuffleCursor<=RANDOM_HISTORY)return false
 // Trim in chunks so normal track transitions remain small checkpoint writes.
 const keep=new Set(s.shuffleOrder.slice(s.shuffleCursor-50)),map=[],queue=[]
 s.queue.forEach((t,i)=>{map.push(keep.has(i)?queue.length:-1);if(keep.has(i))queue.push(t)})
 const {order,cursor}=remapShuffle(s.shuffleOrder,s.shuffleCursor,map)
 s.index=map[s.index]??-1;s.queue=queue;s.shuffleOrder=order;s.shuffleCursor=cursor
 return true
}
export function rollingRequest(s){
 const pending=upNextIndices(s)
 return {selection:{...s.rollingSelection},exclude:[...new Set([currentTrack(s)?.id,...pending.map(i=>s.queue[i].id)].filter(Boolean))],recent:[...s.rollingRecent],limit:RANDOM_BATCH-pending.length}
}
export function acceptRollingTracks(s,result,recent){
 const pending=upNextIndices(s)
 const blocked=new Set([currentTrack(s)?.id,...pending.map(i=>s.queue[i].id),...s.rollingRecent.filter(id=>!recent.includes(id))])
 const items=[];const room=RANDOM_BATCH-pending.length
 for(const t of result.items){if(items.length>=room)break;if(t.available!==0&&!blocked.has(t.id)){blocked.add(t.id);items.push(t)}}
 const oldLength=s.queue.length,changed=s.rollingTotal!==result.total
 s.rollingTotal=result.total
 if(items.length){s.queue.push(...items);s.shuffleOrder.push(...items.map((_,i)=>oldLength+i));s.shuffleNext=[]}
 return {added:items.length,changed}
}
