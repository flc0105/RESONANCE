import test from 'node:test'
import assert from 'node:assert/strict'
import {src,script,instantiate,ref,computed} from '../fixtures/ui-action-fixture.mjs'

test('API helper sends multipart with browser-generated boundaries and preserves JSON contracts',async()=>{
  const {api}=await import('../../../frontend/src/core/http/api.js');const old=globalThis.fetch,calls=[]
  try{
    globalThis.fetch=async (...args)=>{calls.push(args);return {ok:true,status:200,json:async()=>({ok:true})}}
    const form=new FormData();form.append('image',new Blob(['test']),'a.png')
    await api('/artists/7/avatar','POST',form);await api('/settings','PUT',{x:1})
    assert.equal(calls[0][1].body,form);assert.equal(calls[0][1].headers['Content-Type'],undefined);assert.equal(calls[0][1].headers['X-Resonance-Request'],'1')
    assert.equal(calls[1][1].headers['Content-Type'],'application/json');assert.equal(calls[1][1].body,'{"x":1}')
  }finally{globalThis.fetch=old}
})


