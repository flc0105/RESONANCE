import {streamLabel,fileSize} from './stream-quality.js'

// Shared, presentation-only audio specification and source classification.
export const knownNumber=value=>Number(value)>0&&Number.isFinite(Number(value))
export const codec=s=>{const name=(s?.codec||'').toUpperCase();return name==='UNKNOWN'?'':name}
export const isLossySource=s=>['AAC','MP3','OGG','OPUS','VORBIS','WMA','WMAV1','WMAV2','WMAPRO','MP2','AC3','EAC3'].includes(codec(s))
export const isLosslessSource=s=>['FLAC','ALAC','WAV','AIF','AIFF','APE','WAVPACK','TTA','PCM'].includes(codec(s))||codec(s).startsWith('PCM_')
export const join=parts=>parts.filter(Boolean).join(' · ')
export const kbps=value=>knownNumber(value)?`${Math.round(value/1000)} kbps`:''
export const khz=value=>knownNumber(value)?`${value/1000} kHz`:''
const size=s=>Number.isFinite(s?.size)&&s.size>=0?fileSize(s.size):''
export function describeSpec(s){
 if(!s)return '—'
 const code=codec(s),name=code==='PCM FLOAT'?'PCM Float':code,bits=knownNumber(s.bits),rate=knownNumber(s.rate)
 if(isLossySource(s))return [name,kbps(s.bitrate)].filter(Boolean).join(' ')
 if(bits&&rate&&name)return streamLabel({...s,codec:name})
 if(bits&&rate)return `${s.bits}/${s.rate/1000}`
 return [name,bits?`${s.bits} bit`:'',rate?khz(s.rate):''].filter(Boolean).join(' ')||'—'
}
export function describeSource(s){
 const title=describeSpec(s),lossy=isLossySource(s)
 return {label:'SOURCE',title,detail:join([lossy?'Lossy':'',size(s),knownNumber(s?.channels)?`${s.channels} ch`:'']),tone:lossy?'conversion':isLosslessSource(s)?'good':'neutral'}
}
export function describeStream(s){
 if(!s)return ''
 const channels=knownNumber(s.channels)?`${s.channels} ch`:''
 return isLossySource(s)?join([khz(s.rate),channels,size(s)]):join([size(s),channels,kbps(s.bitrate)])
}
