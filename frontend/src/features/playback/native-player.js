import {defineStore} from 'pinia'
import {api} from '../../core/http/api'
import {queueState,currentTrack,upNextIndices,upNextTracks,queuePosition,queueView} from './queue-state.js'

const endpoint='/playback/native'
export const nativeRequest=(path,method='GET',data,signal)=>api(endpoint+path,method,data,signal)
const retiredEpochs=new WeakMap()
export function resetNative(store){retiredEpochs.delete(store);store.$reset()}
const initial=()=>({...queueState(),epoch:null,revision:-1,stateRevision:-1,queueRevision:0,generation:0,playing:false,position:0,duration:0,volume:.2,loading:false,error:'',native:{settings:{mpvPath:'',device:null,exclusive:false,exclusiveChannelWorkaround:true,volumes:{}},runtime:null}})
export const useNativePlayer=defineStore('native-player',{
 state:initial,
 getters:{current:currentTrack,upNextIndices,upNext:upNextTracks,queuePosition,queueView},
 actions:{
  hasRetiredEpoch(epoch){return retiredEpochs.get(this)?.has(epoch)??false},
  applyState(value){
   if(!value?.epoch)return false
   let retired=retiredEpochs.get(this);if(!retired){retired=new Set();retiredEpochs.set(this,retired)}
   if(retired.has(value.epoch))return false
   const same=this.epoch===value.epoch
   if(same&&value.revision<this.stateRevision)return false
   if(!same&&this.epoch)retired.add(this.epoch)
   const preserve=same&&this.generation===value.generation&&this.revision>value.revision
   this.$patch({...value,stateRevision:value.revision,...(preserve?{position:this.position,revision:this.revision}:{})});return true
  },
  applyPosition(value){if(value?.epoch===this.epoch&&value.generation===this.generation&&value.revision>=this.revision){this.position=value.position;this.revision=value.revision;return true}return false},
 }
})
