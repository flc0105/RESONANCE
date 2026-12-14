import {readonly} from 'vue'

// The public state and command contract is deliberately finite. The underlying
// Store may have arbitrary private actions, but they are not exported here.
export const playbackStateFields = Object.freeze([
  'queue','index','current','upNext','upNextIndices','queuePosition','queueView',
  'playing','position','duration','volume','loading','error','shuffle','repeat',
  'rollingSelection','rollingTotal'
])
export const playbackCommands = Object.freeze([
  'playTrack','playList','startRandom','playQueueItem','add','remove','move',
  'next','prev','toggle','resume','pause','reset','seek','setVolume','toggleShuffle','cycleRepeat'
])

export function createPlaybackContract(getStore, getCommands=getStore) {
  const state = {}, commands = {}
  for (const key of playbackStateFields) {
    Object.defineProperty(state, key, {enumerable:true,get:()=>{const value=getStore()[key];return value!==null&&typeof value==='object'?readonly(value):value}})
  }
  for (const key of playbackCommands) {
    commands[key] = (...args)=>getCommands()[key](...args)
  }
  commands.dismissError = ()=>{getStore().error=''}
  return {state:Object.freeze(state),commands:Object.freeze(commands)}
}
