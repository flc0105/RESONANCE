export const defaultPresentation=Object.freeze({mode:'avatar',x:50,y:20,blur:36})
const clamp=value=>Math.max(0,Math.min(100,value))
// object-position percentages describe the overflow, not the visible frame.
export function cropOverflow(width,height,imageWidth,imageHeight){
  if(!(width>0&&height>0&&imageWidth>0&&imageHeight>0))return {x:0,y:0}
  const scale=Math.max(width/imageWidth,height/imageHeight)
  return {x:Math.max(0,imageWidth*scale-width),y:Math.max(0,imageHeight*scale-height)}
}
export function moveCrop(start,overflow,dx,dy){
  return {x:overflow.x>0.01?clamp(start.x-dx/overflow.x*100):start.x,
    y:overflow.y>0.01?clamp(start.y-dy/overflow.y*100):start.y}
}
export const cropPosition=({x,y})=>`${x}% ${y}%`
