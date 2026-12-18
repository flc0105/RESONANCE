// Normalized circle lengths keep arc geometry independent of the rendered size.
const colors=['#7774df','#56a69d','#a38bd3','#d2a066','#c58199','#8499bc']
export function genreTotal(rows){return Math.max(0,Number(rows[0]?.total_seconds)||rows.reduce((sum,row)=>sum+Number(row.seconds||0),0))}
export function genreSegments(rows){
  const total=genreTotal(rows)
  if(!total)return []
  const entries=rows.filter(row=>row.seconds>0).map((row,i)=>({...row,color:colors[i%colors.length]}))
  const rest=Math.max(0,total-entries.reduce((sum,row)=>sum+Number(row.seconds),0))
  if(rest>0.001)entries.push({id:null,name:'其他',seconds:rest,color:'#85858c'})
  let start=0
  return entries.map(row=>{
    const length=100*row.seconds/total
    const full=entries.length===1&&length>=99.999
    // Flat ends and small proportional gaps preserve tiny slices without a background track.
    const gap=full?0:Math.min(.45,length*.15)
    const dash=Math.max(0,length-gap)
    const offset=full?0:-(start+gap/2)
    start+=length
    return {...row,length,dash:`${dash} ${100-dash}`,offset}
  })
}
