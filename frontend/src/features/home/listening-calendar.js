// Use UTC only for calendar arithmetic on already localized date labels.
// Each column is Sunday–Saturday; out-of-range cells are null, while future days retain seconds: null.
export function calendarWeeks(days){
  if(!days.length)return []
  const weeks=[]
  for(const day of days){
    const date=new Date(day.date+'T00:00:00Z'),weekday=date.getUTCDay()
    if(!weeks.length||weekday===0)weeks.push({days:Array(7).fill(null),month:''})
    const week=weeks.at(-1);week.days[weekday]=day
    if((weeks.length===1&&!week.month)||date.getUTCDate()===1)week.month=`${date.getUTCMonth()+1}月`
  }
  return weeks
}
export function listeningLevel(seconds){return seconds<=0?0:seconds<1800?1:seconds<3600?2:seconds<10800?3:4}
export function listeningDayLabel(day){
  const seconds=Math.round(day.seconds),h=Math.floor(seconds/3600),m=Math.floor(seconds/60)%60,s=seconds%60
  return `${day.date} · ${h?h+' 小时 ':''}${m?m+' 分钟 ':''}${s?s+' 秒':!h&&!m?'0 秒':''}`.trim()
}
