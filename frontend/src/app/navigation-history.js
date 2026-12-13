// Track physical router-history positions, not a second navigation stack.
// Only the shell arrows skip older duplicates; native browser traversal is unchanged.
export function createNavigationHistory(router,{bounded=false}={}){
  const history=router.options.history,entries=new Map([[0,router.currentRoute.value.fullPath]])
  let index=0,pop=null,forwardEnd=bounded?0:null
  const push=history.push,replace=history.replace
  const stopListen=history.listen((to,_from,info)=>{pop={index:(pop?.index??index)+info.delta,known:info.delta!==0,path:to}})
  history.push=function(...args){
    const result=push.apply(this,args)
    if(pop){index=pop.index;pop=null}
    for(const key of entries.keys())if(key>index)entries.delete(key)
    entries.set(++index,router.resolve(args[0]).fullPath);forwardEnd=index
    return result
  }
  history.replace=function(...args){
    const result=replace.apply(this,args)
    if(pop){index=pop.index;pop=null}
    entries.set(index,router.resolve(args[0]).fullPath)
    return result
  }
  const stopAfter=router.afterEach((to,_from,failure)=>{
    if(failure){if(pop?.path===to.fullPath)pop=null;return}
    if(pop){
      if(!pop.known){entries.clear();forwardEnd=null}
      index=pop.index;pop=null
    }
    entries.set(index,to.fullPath)
  })
  function move(direction){
    const latest=new Map()
    for(const [position,path] of entries)if(!latest.has(path)||latest.get(path)<position)latest.set(path,position)
    const current=entries.get(index)
    for(let next=index+direction;;next+=direction){
      if(!entries.has(next)){
        // A refresh or native traversal can expose unknown history. Do not guess across a gap.
        if(next===index+direction&&(direction<0?(!bounded||next>=0):(forwardEnd===null||next<=forwardEnd)))router.go(direction)
        return
      }
      const path=entries.get(next)
      if(path!==current&&latest.get(path)===next){router.go(next-index);return}
    }
  }
  function dispose(){stopListen();stopAfter();history.push=push;history.replace=replace}
  return {back:()=>move(-1),forward:()=>move(1),dispose}
}
