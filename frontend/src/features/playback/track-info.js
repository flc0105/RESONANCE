import {hasTrackValue,formatTrackValue} from '../metadata/track-value.js'
import {time} from '../../shared/format/media.js'
import {fileSize} from './stream-quality.js'

// Prefer the original date tags, preserving the complete value rather than only its year.
const dateFields=[['date','©day','tdrc'],['releasedate','release date','release_date','tdrl'],['year','tyer','releaseyear','release year','release_year'],['originaldate','original date','original_date','originalreleasedate','original release date','tdor'],['originalyear','original year','original_year','originalreleaseyear','tory']]
const dateText=value=>{const text=String(value??'').trim();return /^(?!0000)\d{4}(?=$|[-/. T年])/.test(text)?text:''}
export function displayTrackDate(track){
  for(const keys of dateFields){
    for(const key of keys){
      for(const [name,value] of track.tags||[]){
        if(String(name).trim().toLowerCase()===key){const date=dateText(value);if(date)return date}
      }
    }
  }
  return dateText(track.date)
}
export function trackInfoFields(track,plays=0){
  if(!track)return {}
  const fields={'曲名':track.title,'艺术家':track.artist,'专辑':track.album,'专辑艺术家':track.albumartist,'日期':displayTrackDate(track),'播放次数':plays,'音源':track.source,'编码':track.codec,'位深':track.bits||'未知','采样率':track.rate?`${track.rate} Hz`:'未知','声道':track.channels||'未知','码率':track.bitrate?`${Math.round(track.bitrate/1000)} kbps`:'未知','时长':time(track.duration),'文件大小':fileSize(track.size),'路径':track.rel}
  for(const [key,label] of Object.entries({composer:'Composer',lyricist:'Lyricist',arranger:'Arranger',producer:'Producer',credits:'Credits',genre:'Genre',copyright:'Copyright',isrc:'ISRC',release_date:'Release Date'})){
    if(hasTrackValue(track.track_meta?.meta?.[key]))fields[label]=formatTrackValue(track.track_meta.meta[key])
  }
  if(track.codec==='FLAC'||track.audio_md5!=null||track.vendor!=null){
    fields['原始音频 MD5']=track.audio_md5==='0'.repeat(32)?'未写入':track.audio_md5
    fields['厂商字符串']=track.vendor
  }
  return fields
}
