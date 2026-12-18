const colors=['#7774e3','#a19cf2','#5351ba','#c4b5fd','#8276b6','#a7a9ce']
const radius=48,halfWidth=7,turn=2*Math.PI
const point=(radius,angle)=>`${60+radius*Math.cos(angle)} ${60+radius*Math.sin(angle)}`
const arc=(radius,angle,large=0,sweep=1)=>`A ${radius} ${radius} 0 ${large} ${sweep} ${angle}`

function ringPath(start,end){
  const span=end-start
  // Extremely narrow slices taper into a rounded dot instead of a radial hairline.
  const halfSine=Math.sin(Math.min(span/2,Math.PI/2))
  const width=Math.min(halfWidth,radius*halfSine*1.1)
  const outer=radius+width,inner=radius-width
  if(span>=turn-1e-10){
    const mid=start+Math.PI
    return `M ${point(outer,start)} ${arc(outer,point(outer,mid))} ${arc(outer,point(outer,start))} Z M ${point(inner,start)} ${arc(inner,point(inner,mid),0,0)} ${arc(inner,point(inner,start),0,0)} Z`
  }
  // Round each corner inside its own sector. Small sectors reduce the radius
  // rather than switching to flat stroke caps or overlapping their neighbors.
  const corner=Math.min((outer-inner)/2,outer*halfSine/(1+halfSine)*.98,inner*halfSine*.98/Math.max(1-halfSine,1e-12))
  const outAngle=Math.asin(corner/(outer-corner)),inAngle=Math.asin(corner/(inner+corner))
  const outEdge=Math.sqrt(outer*(outer-2*corner)),inEdge=Math.sqrt(inner*(inner+2*corner))
  return [
    `M ${point(outer,start+outAngle)}`,
    arc(outer,point(outer,end-outAngle),Number(span-2*outAngle>Math.PI)),
    arc(corner,point(outEdge,end)),
    `L ${point(inEdge,end)}`,
    arc(corner,point(inner,end-inAngle)),
    arc(inner,point(inner,start+inAngle),Number(span-2*inAngle>Math.PI),0),
    arc(corner,point(inEdge,start)),
    `L ${point(outEdge,start)}`,
    arc(corner,point(outer,start+outAngle)),
    'Z'
  ].join(' ')
}

export function genreTotal(rows){return Math.max(0,Number(rows[0]?.total_seconds)||rows.reduce((sum,row)=>sum+Number(row.seconds||0),0))}
export function genreSegments(rows){
  const total=genreTotal(rows)
  if(!total)return []
  const entries=rows.filter(row=>row.seconds>0).map((row,i)=>({...row,color:colors[i%colors.length]}))
  const rest=Math.max(0,total-entries.reduce((sum,row)=>sum+Number(row.seconds),0))
  if(rest>0.001)entries.push({id:null,name:'其他',seconds:rest,color:'#85858c'})
  let start=-Math.PI/2
  return entries.map(row=>{
    const length=100*row.seconds/total,span=turn*length/100
    const gap=entries.length===1?0:Math.min(turn*.008,span*.15)
    const path=ringPath(start+gap/2,start+span-gap/2)
    const midAngle=start+span/2
    start+=span
    return {...row,length,path,midAngle}
  })
}

export function genreSegmentOffset(row,distance=2){
  const angle=Number(row?.midAngle)
  if(!Number.isFinite(angle)||Number(row?.length)>=99.999)return ''
  return `translate(${(Math.cos(angle)*distance).toFixed(2)} ${(Math.sin(angle)*distance).toFixed(2)})`
}
