export const qualityOptions=[{value:'original',label:'Original · 原始文件'},{value:'flac96',label:'Hi-Res 96 · FLAC 24/96'},{value:'flac48',label:'Hi-Res 48 · FLAC 24/48'},{value:'flac44',label:'CD Quality · FLAC 16/44.1'},{value:'aac320',label:'AAC 320'},{value:'aac256',label:'AAC 256'},{value:'aac128',label:'AAC 128'}]
export function selectableQualityOptions(capabilities={},compact=false){return qualityOptions.map(o=>({...o,label:compact?({original:'Original',flac96:'24/96',flac48:'24/48',flac44:'16/44.1'})[o.value]||o.label:o.label,disabled:o.value!=='original'&&(capabilities.ffmpeg===false||capabilities.ffprobe===false)}))}
export function streamLabel(s){if(!s)return '—';if(s.codec==='AAC')return `AAC${s.bitrate?' '+Math.round(s.bitrate/1000)+' kbps':''}`;return `${s.codec||'Unknown'}${s.bits?' '+s.bits:''}${s.rate?'/'+s.rate/1000:''}`}
export function fileSize(n){return Number.isFinite(n)&&n>=0?`${(n/1024**2).toFixed(2)} MiB`:'未知'}
export const defaultStreaming={default_quality:'original',prefetch:true,max_cache_mib:512,ttl_hours:24,auto_clean:true}

// Lightweight summary of the already-published device rate.
export function nativeOutputLabel(runtime){const rate=runtime?.hardware?.rate;return Number.isFinite(rate)&&rate>0?`${rate/1000} kHz`:'—'}
