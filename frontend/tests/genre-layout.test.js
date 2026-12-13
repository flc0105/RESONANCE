import test from 'node:test'
import assert from 'node:assert/strict'
import {genreSpans,genreColumns} from '../src/features/library/genre-layout.js'
test('genre tiles follow the ordered four-column templates and exact tails',()=>{
 const layouts=[[],[2],[2,2],[2,1,1],[1,1,1,1],[2,1,1,2,2],[2,1,1,1,2,1],[2,1,1,1,1,1,1],[2,1,1,1,2,1,2,2],[2,1,1,1,2,1,1,1,2]]
 for(const [n,expected] of layouts.entries())assert.deepEqual(genreSpans(n,4),expected)
 for(let cols=1;cols<=4;cols++)for(let n=0;n<200;n++){
  const s=genreSpans(n,cols);assert.equal(s.length,n);let used=0
  for(const width of s){assert.ok(width>=1&&width<=Math.min(2,cols));used+=width;assert.ok(used<=cols);if(used===cols)used=0}
 }
 assert.deepEqual([200,320,660,960].map(genreColumns),[1,2,3,4])
})
