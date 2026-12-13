export async function api(path,method='GET',data,signal,{keepalive=false,headers={}}={}){
  const multipart=typeof FormData!=='undefined' && data instanceof FormData
  const res=await fetch('/api'+path,{method,signal,...(keepalive?{keepalive:true}:{}),credentials:'same-origin',headers:{...headers,'X-Resonance-Request':'1',...(data!==undefined&&!multipart?{'Content-Type':'application/json'}:{})},...(data!==undefined?{body:multipart?data:JSON.stringify(data)}:{})})
  if(res.status===401 && path!='/login'){ window.dispatchEvent(new Event('auth-expired')) }
  const json=await res.json().catch(()=>({error:`HTTP ${res.status}`})); if(!res.ok) {const error=new Error(json.error||`HTTP ${res.status}`);error.status=res.status;error.code=json.code;throw error;} return json
}
export const query=(params)=>new URLSearchParams(Object.entries(params).filter(([k,v])=>v!==null&&v!==undefined)).toString()
export const time=(seconds)=>{const n=Math.max(0,Math.floor(Number(seconds)||0));return `${Math.floor(n/60)}:${String(n%60).padStart(2,'0')}`}
// Album totals use whole minutes; short releases retain seconds rather than displaying zero minutes.
export const albumDuration=(seconds)=>{const n=Math.max(0,Math.floor(Number(seconds)||0));if(n<60)return `${n}秒`;const minutes=Math.floor(n/60),hours=Math.floor(minutes/60);return hours?`${hours}小时${minutes%60}分钟`:`${minutes}分钟`}
export const quality=(t)=>t?`${t.codec||''}${t.bits?` ${t.bits}`:''}${t.rate?`/${t.rate/1000}`:''}`.trim():'—'
