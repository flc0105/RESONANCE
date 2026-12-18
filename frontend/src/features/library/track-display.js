import {computed,reactive} from 'vue'
import {browserStorage,readAlbumTrackView,saveAlbumTrackView,readTrackColumns,saveTrackColumns,TRACK_TABLE_COLUMN_IDS} from '../../app/session/session-state.js'

export const TRACK_TABLE_COLUMNS=Object.freeze([
 {id:'artist',label:'艺术家'},
 {id:'quality',label:'规格'},
 {id:'duration',label:'时长'},
 {id:'plays',label:'播放次数'}
])

const storage=browserStorage()
const state=reactive({
 albumView:readAlbumTrackView(storage),
 albumColumns:readTrackColumns(storage,'album'),
 libraryColumns:readTrackColumns(storage,'library')
})
const columnIds=TRACK_TABLE_COLUMNS.map(column=>column.id)
if(columnIds.length!==TRACK_TABLE_COLUMN_IDS.length||columnIds.some(id=>!TRACK_TABLE_COLUMN_IDS.includes(id)))throw new Error('Track table column definitions do not match persisted column IDs')

export function useTrackDisplayPreferences(scope='library'){
 const target=scope==='album'?'album':'library'
 const columns=computed(()=>state[target==='album'?'albumColumns':'libraryColumns'])
 const view=computed(()=>target==='album'?state.albumView:'table')
 function setView(value){
  if(target!=='album'||!['table','list'].includes(value))return false
  state.albumView=value
  return saveAlbumTrackView(storage,value)
 }
 function setColumns(value){
  const next=columnIds.filter(id=>Array.isArray(value)&&value.includes(id))
  state[target==='album'?'albumColumns':'libraryColumns']=next
  return saveTrackColumns(storage,target,next)
 }
 function resetColumns(){return setColumns(columnIds)}
 return {columns,view,setView,setColumns,resetColumns}
}
