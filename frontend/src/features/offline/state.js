import {browserStorage} from '../../app/session/session-state.js'
const storage=browserStorage(),prefix='resonance.offline.'
export const read=key=>{try{return storage.getItem(prefix+key)}catch{return null}}
export function write(key,value){try{value===null?storage.removeItem(prefix+key):storage.setItem(prefix+key,value);return true}catch{return false}}
export const eligible=()=>read('eligible')==='1'
export function access(allowed){write('eligible',allowed?'1':null);if(!allowed)write('mode',null)}
export const cachePolicy=()=>read('cache')==='full'?'full':'range'
let offline=false
export const isOffline=()=>offline
export function setOffline(value){offline=!!value}
export const offlinePaths=['/downloads','/now-playing','/lyrics','/credits','/info','/signal','/queue','/menu']
export async function probeSession(){
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),2500)
  try{const r=await fetch('/api/session',{credentials:'same-origin',cache:'no-store',signal:controller.signal});if(!r.ok){const e=new Error('HTTP '+r.status);e.status=r.status;throw e}return await r.json()}finally{clearTimeout(timer)}
}
// The root document hosts both modes. Only an actual session denial revokes local access.
export async function chooseOffline(probe=probeSession){
  if(!eligible())return false
  if(read('mode')==='offline')return true
  try{const s=await probe();if(!s.authenticated||s.must_change_password)access(false);return false}
  catch(e){if([401,403].includes(e.status)){access(false);return false}return true}
}
let warming,modeNavigator,switching=false
export function setModeNavigator(navigate){modeNavigator=navigate}
export function warmShell(){
  if(import.meta.env?.DEV)return Promise.resolve(false)
  if(!warming){const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),5000);warming=fetch('/',{cache:'reload',credentials:'same-origin',signal:controller.signal}).then(async r=>{
    if(!r.ok||r.headers.get('X-Resonance-Offline-Shell')!=='1')return false
    await r.text();return true
  }).catch(()=>false).finally(()=>{clearTimeout(timer);warming=null})}
  return warming
}
async function navigateMode(value){
  if(switching)return
  switching=true
  try{
    if(!modeNavigator)throw new Error('播放器尚未初始化')
    if(!write('mode',value?'offline':null))throw new Error('无法保存播放模式')
    await modeNavigator(value)
  }finally{switching=false}
}
export async function enterOffline(){
  if(!eligible())throw new Error('请先登录音乐库')
  await navigateMode(true)
}
export async function enterOnline(){
  if(switching)return
  try{const s=await probeSession();if(!s.authenticated||s.must_change_password)access(false)}
  catch(e){if([401,403].includes(e.status))access(false);else throw new Error('服务器不可达，仍处于离线模式')}
  await navigateMode(false)
}
