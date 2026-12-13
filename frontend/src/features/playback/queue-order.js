export function shuffledIndices(indices,random=Math.random){
 const result=[...indices]
 for(let i=result.length-1;i>0;i--){const j=Math.floor(random()*(i+1));[result[i],result[j]]=[result[j],result[i]]}
 return result
}
export function newShuffleOrder(length,first=-1,random=Math.random){
 const indices=Array.from({length},(_,i)=>i)
 return first>=0&&first<length?[first,...shuffledIndices(indices.filter(i=>i!==first),random)]:shuffledIndices(indices,random)
}
export function nextShuffleOrder(length,last,random=Math.random){
 const order=newShuffleOrder(length,-1,random)
 // Avoid repeating the last track at a repeat-all cycle boundary.
 if(order.length>1&&order[0]===last){const j=1+Math.floor(random()*(order.length-1));[order[0],order[j]]=[order[j],order[0]]}
 return order
}
export function validShuffleState(order,cursor,length,index){
 return Array.isArray(order)&&order.length===length&&new Set(order).size===length&&order.every(i=>Number.isInteger(i)&&i>=0&&i<length)&&Number.isInteger(cursor)&&cursor>=-1&&cursor<length&&(index===-1||order[cursor]===index)
}
export function remapShuffle(order,cursor,map){
 return {order:order.map(i=>map[i]).filter(i=>i>=0),cursor:order.slice(0,cursor+1).filter(i=>map[i]>=0).length-1}
}
export function sequentialNext(length,index,repeat){return !length?-1:index+1<length?index+1:repeat==='all'?0:-1}
