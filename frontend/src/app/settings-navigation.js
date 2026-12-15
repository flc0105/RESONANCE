const sections=[{id:'playback',label:'播放'},{id:'library',label:'音乐库',online:true},{id:'appearance',label:'外观'},{id:'extensions',label:'插件',online:true},{id:'account',label:'账户'}]
export function settingsTabs(online){return sections.filter(section=>!section.online||online)}
export function settingsSection(section,online){return settingsTabs(online).some(tab=>tab.id===section)?section:sections[0].id}
export function settingsLocation(section){if(!sections.some(tab=>tab.id===section))throw Error('Unknown settings section');return {path:'/settings',query:{section}}}
// Route changes use the shell's normal scroll reset; a repeated shortcut still returns to the section header.
export function openSettingsSection(router,section,scroll=()=>document.getElementById('settings')?.scrollIntoView({block:'start'})){
  const target=settingsLocation(section),current=router.currentRoute.value
  if(current.path===target.path&&current.query.section===section){scroll();return}
  return router.push(target)
}
