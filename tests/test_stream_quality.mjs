import test from 'node:test'
import assert from 'node:assert/strict'
import {nextIndex,streamLabel,fileSize,qualityOptions} from '../frontend/src/stream-quality.js'
test('seven profiles and real sizes',()=>{assert.equal(qualityOptions.length,7);assert.equal(streamLabel({codec:'AAC',bitrate:255123}),'AAC 255 kbps');assert.equal(streamLabel({codec:'FLAC',bits:24,rate:96000}),'FLAC 24/96');assert.equal(fileSize(1048576),'1.00 MiB');assert.equal(fileSize(undefined),'未知')})
test('shuffle prefetch uses the same planned index on next',()=>{const q=[1,2,3];const n=nextIndex(q,0,true,'off',-1,()=>.9);assert.equal(n,2);assert.equal(nextIndex(q,0,true,'off',n,()=>0),2);assert.equal(nextIndex(q,2,false,'all'),0);assert.equal(nextIndex(q,2,false,'off'),-1)})
