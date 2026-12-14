import test from 'node:test'
import assert from 'node:assert/strict'
import {streamLabel,fileSize,qualityOptions} from '../../../frontend/src/features/playback/stream-quality.js'
test('seven profiles and real sizes',()=>{assert.equal(qualityOptions.length,7);assert.equal(streamLabel({codec:'AAC',bitrate:255123}),'AAC 255 kbps');assert.equal(streamLabel({codec:'FLAC',bits:24,rate:96000}),'FLAC 24/96');assert.equal(fileSize(1048576),'1.00 MiB');assert.equal(fileSize(undefined),'未知')})
