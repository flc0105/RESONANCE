export async function api(path,method='GET',data,signal,{keepalive=false}={}){
  const multipart=typeof FormData!=='undefined' && data instanceof FormData
  const res=await fetch('/api'+path,{method,signal,...(keepalive?{keepalive:true}:{}),credentials:'same-origin',headers:{'X-Resonance-Request':'1',...(data!==undefined&&!multipart?{'Content-Type':'application/json'}:{})},...(data!==undefined?{body:multipart?data:JSON.stringify(data)}:{})})
  if(res.status===401 && path!='/login'){ window.dispatchEvent(new Event('auth-expired')) }
  const json=await res.json().catch(()=>({error:`HTTP ${res.status}`})); if(!res.ok) {const error=new Error(json.error||`HTTP ${res.status}`);error.status=res.status;throw error;} return json
}
export const query=(params)=>new URLSearchParams(Object.entries(params).filter(([k,v])=>v!==null&&v!==undefined)).toString()
export const time=(seconds)=>{const n=Math.max(0,Math.floor(Number(seconds)||0));return `${Math.floor(n/60)}:${String(n%60).padStart(2,'0')}`}
export const quality=(t)=>t?`${t.codec||''}${t.bits?` ${t.bits}`:''}${t.rate?`/${t.rate/1000}`:''}`.trim():'—'
