import {ref} from 'vue'

// An empty comparison proceeds synchronously. A conflict waits for the shared dialog.
export function useIsrcConfirmation(){
  const conflicts=ref([])
  let pending=null
  function settle(accepted){
    const request=pending
    pending=null;conflicts.value=[]
    if(!request)return
    if(!accepted){request.resolve(false);return}
    try{request.resolve(request.apply())}catch(error){request.reject(error)}
  }
  function run(rows,apply){
    if(pending)return false
    if(!rows.length)return apply()
    return new Promise((resolve,reject)=>{
      pending={apply,resolve,reject};conflicts.value=rows
    })
  }
  return {conflicts,run,settle}
}
