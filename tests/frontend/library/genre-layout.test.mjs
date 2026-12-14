import test from 'node:test'
import assert from 'node:assert/strict'
import {genreSpans,genreColumns} from '../../../frontend/src/features/library/genre-layout.js'
test('genre tile layout covers every item without overflowing the grid',()=>{
 for(let cols=1;cols<=4;cols++)for(let n=0;n<200;n++){
  const s=genreSpans(n,cols);assert.equal(s.length,n);let used=0
  for(const width of s){assert.ok(width>=1&&width<=Math.min(2,cols));used+=width;assert.ok(used<=cols);if(used===cols)used=0}
 }
 for(const width of [200,320,660,960])assert.ok(genreColumns(width)>=1&&genreColumns(width)<=4)
})
