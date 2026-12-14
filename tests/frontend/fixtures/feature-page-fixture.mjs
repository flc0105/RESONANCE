import {readFile} from 'node:fs/promises'

const read=file=>readFile(new URL('../../../frontend/src/'+file,import.meta.url),'utf8')
const modules={
 'features/collections/PlaylistsView.vue':['features/collections/playlist-page.js'],
 'features/settings/SettingsView.vue':['features/settings/settings-page.js','features/settings/admin-settings.js'],
 'features/library/LibraryView.vue':['features/library/library-actions.js','features/library/library-page.js'],
 'features/library/ArtistDetailView.vue':['features/library/artist-aliases.js','features/library/artist-release-groups.js'],
 'features/home/HomeView.vue':['features/home/home-carousel.js','features/home/home-page.js'],
 'features/search/SearchView.vue':['features/search/search-page.js'],
 'features/folders/FoldersView.vue':['features/folders/folder-layout.js','features/folders/folder-menu.js','features/folders/folder-page.js']
}
// Source assertions can inspect the actual view and the modules it delegates to.
// The dependency-injected fixtures execute the real factory declarations and
// actual view setup, rather than an obsolete flattened copy of the old SFC.
export async function readFeatureSource(file){
 const view=await read(file)
 const imports=modules[file]||[]
 return view+(imports.length?'\n// FEATURE_FIXTURE_MODULES\n'+(await Promise.all(imports.map(read))).join('\n'):'')
}
const stripImports=text=>text.replace(/^import .*\n/gm,'')
export function featureScript(text){
 const match=text.match(/<script setup>([\s\S]*?)<\/script>/)
 if(!match)throw new Error('Expected a script setup block')
 const setup=stripImports(match[1])
 const marker='\n// FEATURE_FIXTURE_MODULES\n'
 const factories=text.includes(marker)?text.split(marker)[1]:''
 return factories
  ?stripImports(factories).replace(/^export function /gm,'function ')+'\n'+setup
  :setup
}
