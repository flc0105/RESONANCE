import {newShuffleOrder,nextShuffleOrder,validShuffleState,remapShuffle,sequentialNext} from './queue-order.js'

export function queueState(){
 return {queue:[],index:-1,shuffle:false,repeat:'off',shuffleOrder:[],shuffleCursor:-1,shuffleNext:[],rollingSelection:null,rollingTotal:0,rollingRecent:[]}
}
export const currentTrack=s=>s.queue[s.index]||null
export const queuePosition=s=>s.shuffle?s.shuffleCursor:s.index
export function upNextIndices(s){
 return s.shuffle?s.shuffleOrder.slice(s.shuffleCursor+1):Array.from({length:Math.max(0,s.queue.length-s.index-1)},(_,i)=>s.index+i+1)
}
export const upNextTracks=s=>upNextIndices(s).slice(0,50).map(i=>s.queue[i])
export function queueView(s){
 const cursor=queuePosition(s),start=Math.max(0,cursor-100),end=Math.min(s.queue.length,cursor+101)
 return Array.from({length:Math.max(0,end-start)},(_,k)=>{const position=start+k,i=s.shuffle?s.shuffleOrder[position]:position;return {i,position,song:s.queue[i]}})
}
export function retainAvailableQueue(saved,availableTracks){
 const map=new Map(availableTracks.map(t=>[t.id,t])),indices=[],queue=[]
 for(const t of saved.queue){indices.push(map.has(t.id)?queue.length:-1);if(map.has(t.id))queue.push(map.get(t.id))}
 if(saved.shuffleOrder){const remapped=remapShuffle(saved.shuffleOrder,saved.shuffleCursor,indices);saved.shuffleOrder=remapped.order;saved.shuffleCursor=remapped.cursor}
 saved.index=indices[saved.index]??-1;saved.queue=queue;if(saved.index<0)saved.position=0
}
export function restoreQueue(s,saved,allowRolling){
 s.queue=saved.queue;s.index=saved.index;s.shuffle=saved.shuffle;s.repeat=saved.repeat
 if(allowRolling&&s.shuffle){s.rollingSelection=saved.rollingSelection;s.rollingTotal=saved.rollingTotal;s.rollingRecent=saved.rollingRecent}
 if(s.shuffle&&validShuffleState(saved.shuffleOrder,saved.shuffleCursor,s.queue.length,s.index)){s.shuffleOrder=saved.shuffleOrder;s.shuffleCursor=saved.shuffleCursor;s.shuffleNext=[];return false}
 resetShuffle(s,s.index);return s.shuffle
}
export function replaceQueue(s,items,i,shuffle,accept=t=>t.available!==0){
 const list=[];let first=i===null&&shuffle?-1:0
 for(const [index,t] of items.entries()){
   if(!accept(t))continue
   if(index===i)first=list.length
   list.push(t)
 }
 if(!list.length)return null
 s.queue=list;s.shuffle=shuffle;resetShuffle(s,first)
 return first<0?s.shuffleOrder[0]:first
}
export function resetShuffle(s,first=-1){s.shuffleOrder=s.shuffle?newShuffleOrder(s.queue.length,first):[];s.shuffleCursor=s.shuffle&&first>=0?0:-1;s.shuffleNext=[]}
export function selectShuffle(s,i){
 if(!s.shuffle)return false
 const at=s.shuffleOrder.indexOf(i)
 if(at<0){resetShuffle(s,i);return true}
 // An explicit jump to an unplayed entry promotes it to the next position.
 const promoted=at>s.shuffleCursor+1
 if(promoted){s.shuffleOrder.splice(at,1);s.shuffleOrder.splice(s.shuffleCursor+1,0,i);s.shuffleCursor++}
 else s.shuffleCursor=at
 s.shuffleNext=[];return promoted
}
export function shuffleCandidate(s){
 if(s.shuffleCursor+1<s.shuffleOrder.length)return s.shuffleOrder[s.shuffleCursor+1]
 if(s.rollingSelection||s.repeat!=='all'||!s.queue.length)return -1
 if(!s.shuffleNext.length)s.shuffleNext=nextShuffleOrder(s.queue.length,s.index)
 return s.shuffleNext[0]
}
export function nextQueueIndex(s){return s.shuffle?shuffleCandidate(s):sequentialNext(s.queue.length,s.index,s.repeat)}
export function previousQueueIndex(s){
 if(s.shuffle){const at=s.index<0?s.shuffleCursor:s.shuffleCursor-1;return at>=0?s.shuffleOrder[at]:-1}
 return s.index>0?s.index-1:s.repeat==='all'&&s.queue.length?s.queue.length-1:-1
}
export function beginShuffleCycle(s){
 const cycle=s.shuffle&&s.shuffleCursor+1>=s.shuffleOrder.length
 if(cycle){s.shuffleOrder=s.shuffleNext;s.shuffleCursor=-1;s.shuffleNext=[]}
 return cycle
}
export function materializeShuffleOrder(s){const order=s.shuffleOrder;s.index=s.index<0?-1:order.indexOf(s.index);s.queue=order.map(i=>s.queue[i])}
export function toggleQueueShuffle(s){s.shuffle=!s.shuffle;resetShuffle(s,s.index)}
export function cycleQueueRepeat(s){s.repeat={off:'all',all:'one',one:'off'}[s.repeat];s.shuffleNext=[]}
export function addQueueEntries(s,items,next=false){
 const list=items.filter(t=>t.available!==0);if(!list.length)return false
 if(s.shuffle){
   const oldLength=s.queue.length;s.queue.push(...list)
   const additions=list.map((_,i)=>oldLength+i)
   s.shuffleOrder.splice(next?s.shuffleCursor+1:s.shuffleOrder.length,0,...additions)
 }else s.queue.splice(next?s.index+1:s.queue.length,0,...list)
 s.shuffleNext=[];return true
}
// Remap the order before the store stops a removed active resource; remove the
// entry afterwards so the pause/listening callbacks still see the old track.
export function remapQueueRemoval(s,i){
 if(!s.shuffle)return
 const map=Array.from({length:s.queue.length},(_,j)=>j===i?-1:j>i?j-1:j)
 const {order,cursor}=remapShuffle(s.shuffleOrder,s.shuffleCursor,map);s.shuffleOrder=order;s.shuffleCursor=cursor
}
export function removeQueueEntry(s,i){s.queue.splice(i,1);if(i===s.index)s.index=-1;else if(i<s.index)s.index--}
export function moveQueueEntry(s,i,d){
 if(i<0||i>=s.queue.length)return false
 if(s.shuffle){
   const at=s.shuffleOrder.indexOf(i),j=at+d;if(at<0||j<0||j>=s.shuffleOrder.length)return false
   ;[s.shuffleOrder[at],s.shuffleOrder[j]]=[s.shuffleOrder[j],s.shuffleOrder[at]]
   if(s.index>=0)s.shuffleCursor=s.shuffleOrder.indexOf(s.index)
 }else{
   const j=i+d;if(j<0||j>=s.queue.length)return false
   ;[s.queue[i],s.queue[j]]=[s.queue[j],s.queue[i]];if(s.index===i)s.index=j;else if(s.index===j)s.index=i
 }
 s.shuffleNext=[];return true
}
