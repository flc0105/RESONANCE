import {reactive} from 'vue'
import {defineStore} from 'pinia'
import {createDownloadJobs,downloadState} from './download-jobs.js'

export const useDownloads=defineStore('offline-downloads',()=>{
  const state=reactive(downloadState())
  return {state,...createDownloadJobs(state)}
})
