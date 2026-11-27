import {defineStore} from 'pinia'
import {markRaw} from 'vue'
import {useLibrary} from './library'
import {ListeningSession} from '../listening'
const audio=markRaw(new Audio()); audio.preload='metadata'
let listening=null
const pending=new Map()
let sending=false
async function flushPlays(){if(sending||!pending.size)return;sending=true;try{for(const [id,event] of pending){try{await useLibrary().recordPlay(event);pending.delete(id)}catch(e){if([400,404,422].includes(e.status)){pending.delete(id);continue}break}}}finally{sending=false}}
function sample(){if(!listening)return;listening.sample(audio.currentTime,performance.now(),audio.playbackRate);const event=listening.event();if(event){pending.set(event.session_id,event);flushPlays()}}
function stopListening(){if(!audio.seeking)sample();listening?.stop()}
function newListening(track){listening=track?new ListeningSession(track.id,track.duration):null}

export const usePlayer=defineStore('player',{
 state:()=>({queue:[],index:-1,playing:false,position:0,duration:0,volume:1,shuffle:false,repeat:'off',error:'',loading:false}),
 getters:{current:s=>s.queue[s.index]||null,upNext:s=>s.queue.slice(s.index+1)},
 actions:{
 init(){if(this._initialized)return;this._initialized=true;const store=this;audio.addEventListener('timeupdate',()=>{store.position=audio.currentTime;if(!audio.seeking&&!audio.paused)sample()});audio.addEventListener('durationchange',()=>{if(Number.isFinite(audio.duration)){store.duration=audio.duration}});audio.addEventListener('playing',()=>{if(!listening&&store.current)newListening(store.current);listening?.start(audio.currentTime,performance.now());store.playing=true;store.loading=false;store.error='';store.media()});audio.addEventListener('pause',()=>{stopListening();store.playing=false;store.media()});audio.addEventListener('waiting',()=>{stopListening();store.loading=true});audio.addEventListener('canplay',()=>{store.loading=false});audio.addEventListener('ended',()=>{stopListening();if(store.repeat==='one'){newListening(store.current);audio.currentTime=0;store.resume()}else store.next(true)});audio.addEventListener('error',()=>{listening?.stop();store.loading=false;store.playing=false;store.error='无法播放此文件，请检查文件、登录状态或浏览器格式支持。'});audio.addEventListener('seeking',()=>listening?.stop());audio.addEventListener('seeked',()=>{if(!audio.paused&&!audio.seeking&&audio.readyState>=3)listening?.start(audio.currentTime,performance.now());store.media()});window.addEventListener('online',flushPlays);setInterval(flushPlays,15000);try{this.volume=Number(localStorage.getItem('resonance.volume')??1);audio.volume=Math.min(1,Math.max(0,this.volume))}catch{};if('mediaSession' in navigator){for(const [action,fn] of Object.entries({play:()=>this.resume(),pause:()=>audio.pause(),nexttrack:()=>this.next(),previoustrack:()=>this.prev(),seekto:d=>this.seek(d.seekTime),seekbackward:d=>this.seek(this.position-(d.seekOffset||10)),seekforward:d=>this.seek(this.position+(d.seekOffset||10))})){try{navigator.mediaSession.setActionHandler(action,fn)}catch{}}}},
 playList(items,i=0){const chosen=items[i];const list=items.filter(t=>t.available!==0);if(!list.length){this.error='没有可播放的在线曲目';return}this.queue=list;this.select(Math.max(0,list.indexOf(chosen)))},
 select(i){if(i<0||i>=this.queue.length)return;stopListening();listening=null;audio.pause();this.index=i;newListening(this.current);this.position=0;this.duration=this.current.duration||0;this.error='';this.loading=true;audio.src='/api/stream/'+encodeURIComponent(this.current.id);this.media();this.resume()},
 async resume(){if(!this.current)return;if(audio.ended)newListening(this.current);try{await audio.play()}catch(e){if(e.name!=='AbortError'){this.loading=false;this.error='播放未开始，请再次点击播放或检查文件。'}}},
 toggle(){if(!this.current)return;audio.paused?this.resume():audio.pause()},
 seek(v){if(this.current&&Number.isFinite(Number(v))){const t=Math.max(0,Math.min(this.duration||0,Number(v)));try{stopListening();audio.currentTime=t;this.position=t}catch{}}},
 setVolume(v){this.volume=Math.max(0,Math.min(1,Number(v)));try{audio.volume=this.volume;localStorage.setItem('resonance.volume',String(this.volume))}catch{}},
 add(items){this.queue.push(...items.filter(t=>t.available!==0))},
 next(ended=false){if(!this.queue.length)return;if(this.index<0){this.select(0);return}if(this.shuffle&&this.queue.length>1){const n=(this.index+1+Math.floor(Math.random()*(this.queue.length-1)))%this.queue.length;this.select(n);return}if(this.index+1<this.queue.length)this.select(this.index+1);else if(this.repeat==='all')this.select(0);else if(ended){this.playing=false;this.loading=false}},
 prev(){if(this.position>3)this.seek(0);else if(this.index>0)this.select(this.index-1);else if(this.repeat==='all'&&this.queue.length)this.select(this.queue.length-1);else this.seek(0)},
 cycleRepeat(){this.repeat={off:'all',all:'one',one:'off'}[this.repeat];},
 remove(i){if(i===this.index){stopListening();listening=null;audio.pause();audio.removeAttribute('src');audio.load();this.queue.splice(i,1);this.index=-1;this.position=0;this.duration=0;this.playing=false;this.loading=false}else{this.queue.splice(i,1);if(i<this.index)this.index--}},
 move(i,d){let j=i+d;if(j<0||j>=this.queue.length)return;[this.queue[i],this.queue[j]]=[this.queue[j],this.queue[i]];if(this.index===i)this.index=j;else if(this.index===j)this.index=i},
 reset(){stopListening();listening=null;pending.clear();audio.pause();audio.removeAttribute('src');audio.load();this.queue=[];this.index=-1;this.playing=false;this.position=0;this.duration=0;this.loading=false;this.error='';this.media()},
 media(){if(!('mediaSession'in navigator))return;try{const t=this.current;navigator.mediaSession.metadata=t?new MediaMetadata({title:t.title,artist:t.artist,album:t.album,artwork:t.cover?[{src:location.origin+'/api/artwork/'+t.cover,type:'image/jpeg'}]:[]}):null;navigator.mediaSession.playbackState=t?(this.playing?'playing':'paused'):'none';if(t&&this.duration>0)navigator.mediaSession.setPositionState({duration:this.duration,position:Math.min(this.duration,this.position),playbackRate:1})}catch{}}
 }
})
