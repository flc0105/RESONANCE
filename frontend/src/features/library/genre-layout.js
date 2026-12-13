// Each row is full except the intentionally left-aligned single-item tail.
export function genreSpans(count, columns){
  if(columns===1)return Array(count).fill(1)
  const spans=[];let row=0
  const patterns=columns===4?[[2,1,1],[1,2,1],[1,1,2]]:columns===3?[[2,1],[1,2]]:[[1,1]]
  while(count>columns){const pattern=patterns[row++%patterns.length];spans.push(...pattern);count-=pattern.length}
  if(count===1)spans.push(Math.min(2,columns))
  else if(columns===4&&count===2)spans.push(2,2)
  else if(columns===4&&count===3)spans.push(...patterns[row%patterns.length])
  else if(columns===3&&count===2)spans.push(...patterns[row%patterns.length])
  else spans.push(...Array(count).fill(1))
  return spans
}
export function genreColumns(width){return width>=960?4:width>=660?3:width>=320?2:1}
