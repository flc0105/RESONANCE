import test from 'node:test'
import assert from 'node:assert/strict'
import {humanSize,exactSize} from '../../../frontend/src/extensions/flac_manager/format.js'

test('FLAC size display uses decimal units without changing byte values',()=>{
  for(const [bytes,label] of [[0,'0 B'],[34,'34 B'],[8672,'8.67 KB'],[2182936,'2.18 MB'],[1000000,'1 MB'],[1000000000,'1 GB']]){
    assert.equal(humanSize(bytes),label)
    assert.equal(exactSize(bytes),`${bytes.toLocaleString()} bytes`)
  }
  for(const n of [null,undefined,-1,NaN,Infinity]){
    assert.equal(humanSize(n),'—')
    assert.equal(exactSize(n),'')
  }
})
