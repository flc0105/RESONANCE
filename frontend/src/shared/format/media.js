export const time=(seconds)=>{const n=Math.max(0,Math.floor(Number(seconds)||0));return `${Math.floor(n/60)}:${String(n%60).padStart(2,'0')}`}
// Album totals use whole minutes; short releases retain seconds rather than displaying zero minutes.
export const albumDuration=(seconds)=>{const n=Math.max(0,Math.floor(Number(seconds)||0));if(n<60)return `${n}秒`;const minutes=Math.floor(n/60),hours=Math.floor(minutes/60);return hours?`${hours}小时${minutes%60}分钟`:`${minutes}分钟`}
export const quality=(t)=>t?`${t.codec||''}${t.bits?` ${t.bits}`:''}${t.rate?`/${t.rate/1000}`:''}`.trim():'—'

export function byteSize(bytes) {
  if(!Number.isFinite(bytes)||bytes<0)return '—'
  const units=['B','KiB','MiB','GiB','TiB'];let i=0
  while(bytes>=1024&&i<units.length-1){bytes/=1024;i++}
  return `${i===0?bytes:bytes.toFixed(bytes>=100?0:1)} ${units[i]}`
}
