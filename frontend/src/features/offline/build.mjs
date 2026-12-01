// Build the original Vue entry again as a self-contained document for HTTP cold start.
import {build} from 'vite'
import vue from '@vitejs/plugin-vue'
import {fileURLToPath} from 'node:url'
import {readFile,writeFile,rm} from 'node:fs/promises'
import {join,dirname} from 'node:path'
const root=fileURLToPath(new URL('../../../',import.meta.url)),out=join(root,'dist/offline')
await build({root,configFile:false,publicDir:false,base:'./',plugins:[vue()],define:{'import.meta.env.VITE_OFFLINE_SHELL':JSON.stringify('1')},build:{outDir:out,emptyOutDir:true,modulePreload:false,cssCodeSplit:false,assetsInlineLimit:Infinity,rollupOptions:{output:{inlineDynamicImports:true}}}})
const path=join(out,'index.html');let html=await readFile(path,'utf8')
for(const match of [...html.matchAll(/<script\b[^>]*src="([^"]+)"[^>]*><\/script>/g)]){
  const js=await readFile(join(out,match[1]),'utf8');html=html.replace(match[0],()=>'<script type="module">'+js.replace(/<\/script/gi,'<\\/script')+'</script>')
}
for(const match of [...html.matchAll(/<link\b[^>]*rel="stylesheet"[^>]*href="([^"]+)"[^>]*>/g)]){
  const css=await readFile(join(out,match[1]),'utf8');html=html.replace(match[0],()=>'<style>'+css.replace(/<\/style/gi,'<\\/style')+'</style>')
}
if(/<script\b[^>]*src=|<link\b[^>]*rel="stylesheet"/.test(html)||!html.includes('<script type="module">'))throw new Error('Offline entry is not self-contained')
await writeFile(path,html);await rm(join(out,'assets'),{recursive:true,force:true})
