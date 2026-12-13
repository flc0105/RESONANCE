// A missing resource does not prove that the entire root is offline.
export function playbackNotice({error='',code='',unavailable=false,local=false}={}){
  if(!local&&(unavailable||code==='resource_unavailable'||['File or directory unavailable','Track offline; scan library'].includes(error)))return {title:'音乐资源暂时不可访问',detail:'请检查音乐库目录、外部磁盘或网络挂载是否已连接，也可能是单个文件已移动。',unavailable:true}
  if(error)return {title:'暂时无法加载播放详情',detail:error,unavailable:false}
  return null
}
