export async function api(path,method='GET',data,signal,{keepalive=false,headers={}}={}){
  const multipart=typeof FormData!=='undefined' && data instanceof FormData
  const res=await fetch('/api'+path,{method,signal,...(keepalive?{keepalive:true}:{}),credentials:'same-origin',headers:{...headers,'X-Resonance-Request':'1',...(data!==undefined&&!multipart?{'Content-Type':'application/json'}:{})},...(data!==undefined?{body:multipart?data:JSON.stringify(data)}:{})})
  if(res.status===401 && path!='/login'){ window.dispatchEvent(new Event('auth-expired')) }
  const json=await res.json().catch(()=>({error:`HTTP ${res.status}`})); if(!res.ok) {const error=new Error(json.error||`HTTP ${res.status}`);error.status=res.status;error.code=json.code;throw error;} return json
}
export const query=(params)=>new URLSearchParams(Object.entries(params).filter(([k,v])=>v!==null&&v!==undefined)).toString()
