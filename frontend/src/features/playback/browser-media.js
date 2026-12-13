// Browser presentation and operating-system controls. Playback transitions remain owned by the store.
export function bindMediaSession(navigator,store){
   if('mediaSession' in navigator){
     const handlers={play:()=>store.resume(),pause:()=>store.pause(),nexttrack:()=>store.next(),previoustrack:()=>store.prev(),seekto:d=>store.seek(d.seekTime),seekbackward:d=>store.seek(store.position-(d.seekOffset||10)),seekforward:d=>store.seek(store.position+(d.seekOffset||10))}
     for(const [action,fn] of Object.entries(handlers)){try{navigator.mediaSession.setActionHandler(action,fn)}catch{}}
   }
}
export function clearMediaSession(navigator){
   if('mediaSession' in navigator){for(const action of ['play','pause','nexttrack','previoustrack','seekto','seekbackward','seekforward']){try{navigator.mediaSession.setActionHandler(action,null)}catch{}}try{navigator.mediaSession.metadata=null;navigator.mediaSession.playbackState='none';navigator.mediaSession.setPositionState()}catch{}}
}
export function browserMediaSnapshot(audio,browser,resource){let end=0;try{for(let i=0;i<audio.buffered.length;i++)if(audio.buffered.start(i)<=audio.currentTime&&audio.buffered.end(i)>=audio.currentTime)end=audio.buffered.end(i)}catch{};return {...browser,ready:audio.readyState,network:audio.networkState,buffered:end,paused:audio.paused,ended:audio.ended,support:resource?.stream?.mime?audio.canPlayType(resource.stream.mime):''}}
export async function audioOutput(navigator,audio){let label='System Default',known=false;try{const devices=await navigator.mediaDevices?.enumerateDevices?.();const outputs=devices?.filter(d=>d.kind==='audiooutput')||[];const id=audio.sinkId||'default';const selected=outputs.find(d=>d.deviceId===id);if(selected?.label){label=selected.label;known=true}}catch{}return {output:label,deviceKnown:known}}
export function publishMediaSession(navigator,store,source){if(!('mediaSession'in navigator))return;try{const t=store.current;navigator.mediaSession.metadata=t?new MediaMetadata({title:t.title,artist:t.artist,album:t.album,artwork:source?.artwork(t,store.resource)||[]}):null;navigator.mediaSession.playbackState=t?(store.playing?'playing':'paused'):'none';if(t&&store.duration>0)navigator.mediaSession.setPositionState({duration:store.duration,position:Math.min(store.duration,store.position),playbackRate:1})}catch{}}
