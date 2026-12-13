import {ref,watch,nextTick,provide,onMounted,onUnmounted} from 'vue'
import {createSearchCache,searchCacheKey,searchKeyword} from '../../features/search/global-search.js'

// The cache and keyboard/pointer listeners belong to the application lifetime.
export function useShellSearch({offline,r,router}){
  const search=ref(''),searchInput=ref(null),searchOpen=ref(false),searchArea=ref(null)
  const searchCache=createSearchCache();provide(searchCacheKey,searchCache)
  function showSearch(){if(offline)return;searchOpen.value=true;nextTick(()=>searchInput.value?.focus())}
  function closeSearch(){searchOpen.value=false}
  function find(){const q=searchKeyword(search.value);if(offline||(!q&&r.path!=='/search'))return;router.push({path:'/search',query:{q:q||undefined}})}
  function clearSearchInput(event){if(!event.target.value&&r.path==='/search'&&r.query.q)router.push({path:'/search'})}
  function key(e){if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'){e.preventDefault();showSearch()}else if(e.key==='Escape'&&searchOpen.value)closeSearch()}
  function outsideSearch(e){if(searchOpen.value&&!searchArea.value?.contains(e.target))closeSearch()}
  onMounted(()=>document.addEventListener('pointerdown',outsideSearch,true))
  onUnmounted(()=>document.removeEventListener('pointerdown',outsideSearch,true))
  // Bind session and route watchers in App setup, preserving their initialization order.
  function bindSession({auth,mustChange}){
    watch([auth,mustChange],([allowed,change])=>{if(!allowed||change){searchCache.clear();search.value='';searchOpen.value=false}else if(r.path==='/search'){search.value=searchKeyword(r.query.q);searchOpen.value=true}},{flush:'sync'})
  }
  function bindRoute(){
    watch(()=>[r.path,r.query.q],([path,q],previous)=>{if(path==='/search'){search.value=searchKeyword(q);if(!previous||previous[0]!==path||previous[1]!==q)searchOpen.value=true}},{immediate:true,flush:'sync'})
  }
  return {search,searchInput,searchOpen,searchArea,showSearch,closeSearch,find,clearSearchInput,key,bindSession,bindRoute}
}
