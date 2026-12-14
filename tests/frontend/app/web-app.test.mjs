import assert from 'node:assert/strict'
import {readFileSync,existsSync} from 'node:fs'
import test from 'node:test'
const root=new URL('../../../frontend/',import.meta.url)
const html=readFileSync(new URL('index.html',root),'utf8')
const manifest=JSON.parse(readFileSync(new URL('public/manifest.webmanifest',root),'utf8'))
test('single viewport retains safe-area and requested zoom preferences',()=>{
 assert.equal((html.match(/name="viewport"/g)||[]).length,1)
 for(const value of ['width=device-width','initial-scale=1.0','maximum-scale=1.0','user-scalable=no','viewport-fit=cover'])assert.ok(html.includes(value))
})
test('standalone manifest and iOS icon are present and have correct PNG dimensions',()=>{
 assert.match(html,/rel="manifest" href="\/manifest.webmanifest"/)
 assert.match(html,/name="apple-mobile-web-app-capable" content="yes"/)
 assert.equal(manifest.display,'standalone');assert.equal(manifest.scope,'/');assert.equal(manifest.start_url,'/')
 for(const icon of [...manifest.icons,{src:'/icons/apple-touch-icon.png',sizes:'180x180'}]){
  const png=readFileSync(new URL('public'+icon.src,root));const n=Number(icon.sizes.split('x')[0]);assert.equal(png.readUInt32BE(16),n);assert.equal(png.readUInt32BE(20),n)
 }
 assert.equal(existsSync(new URL('public/service-worker.js',root)),false)
})
