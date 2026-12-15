import {streamLabel,fileSize} from './stream-quality.js'
import representation from '../../../../contracts/audio-representation.json' with {type:'json'}

// Shared, presentation-only audio specification and source classification.
export const knownNumber=value=>Number(value)>0&&Number.isFinite(Number(value))
export const codec=s=>{const name=(s?.codec||'').toUpperCase();return name==='UNKNOWN'?'':name}
export function sourceLossless(s){
 if(typeof s?.lossless==='boolean')return s.lossless

 return null
}
// Explicit codec facts from the current diagnostic request; absent is unknown.
export function classifySpec(s,codecs){
 if(!s)return s
 const name=codec(s)
 return codecs==null?s:{...s,lossless:Object.hasOwn(codecs,name)&&typeof codecs[name]==='boolean'?codecs[name]:null}
}
export const isLossySource=s=>sourceLossless(s)===false
export const isLosslessSource=s=>sourceLossless(s)===true
export function sampleFormat(name){
 if(typeof name!=='string')return null
 const base=name.endsWith('p')?name.slice(0,-1):name
 const key=base==='float'?'flt':base==='double'?'dbl':base
 if(!Object.hasOwn(representation.sampleFormats,key))return null
 const [bits,float]=representation.sampleFormats[key]
 return {bits,float,precision:float?representation.floatPrecision[bits]:bits}
}
export function sourceSample(s){
 if(s?.sample&&typeof s.sample.float==='boolean')return s.sample
 const name=codec(s)
 if(representation.integerCodecs.includes(name))return {float:false}
 if(representation.floatCodecs.includes(name))return {float:true}
 return null
}
export function sourcePrecision(s){
 if(Number.isFinite(s?.precision)&&s.precision>0)return s.precision
 if(!Number.isInteger(s?.bits)||s.bits<=0)return null
 const sample=sourceSample(s)
 return sample?.float===true?representation.floatPrecision[s.bits]??null:sample?.float===false?s.bits:null
}
export const join=parts=>parts.filter(Boolean).join(' · ')
export const kbps=value=>knownNumber(value)?`${Math.round(value/1000)} kbps`:''
export const khz=value=>knownNumber(value)?`${value/1000} kHz`:''
const size=s=>Number.isFinite(s?.size)&&s.size>=0?fileSize(s.size):''
export function describeSpec(s){
 if(!s)return '—'
 const code=codec(s),name=code==='PCM FLOAT'?'PCM Float':code==='PCM INT'?'PCM Int':code,bits=knownNumber(s.bits),rate=knownNumber(s.rate)
 if(isLossySource(s))return [name,kbps(s.bitrate)].filter(Boolean).join(' ')
 if(bits&&rate&&name)return streamLabel({...s,codec:name})
 if(bits&&rate)return `${s.bits}/${s.rate/1000}`
 return [name,bits?`${s.bits} bit`:'',rate?khz(s.rate):''].filter(Boolean).join(' ')||'—'
}
export function describeSource(s){
 const title=describeSpec(s),lossy=isLossySource(s)
 return {label:'SOURCE',title,detail:join([lossy?'Lossy':isLosslessSource(s)?'Lossless':codec(s)?'Lossless unknown':'',lossy?khz(s?.rate):'',size(s),knownNumber(s?.channels)?`${s.channels} ch`:'']),tone:lossy?'conversion':isLosslessSource(s)?'good':'neutral'}
}
export function describeStream(s){
 if(!s)return ''
 const channels=knownNumber(s.channels)?`${s.channels} ch`:''
 return isLossySource(s)?join([khz(s.rate),channels,size(s)]):join([size(s),channels,kbps(s.bitrate)])
}
