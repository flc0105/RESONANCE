import {ref} from 'vue'

// Layout preferences are local to the folder view, not a global store.
export function useFolderLayout(closeMenu){
const layout=ref(null)
let drag=null,initialWidth=224
try{initialWidth=Number(localStorage.getItem('resonance.folderWidth'))||224}catch{}
const treeWidth=ref(Math.max(160,Math.min(520,initialWidth)))
let initialTree=typeof matchMedia==='function'?!matchMedia('(max-width:740px)').matches:true
try{const saved=localStorage.getItem('resonance.folderTreeVisible');if(saved!==null)initialTree=saved==='true'}catch{}
const showTree=ref(initialTree)
function toggleTree(){closeMenu();showTree.value=!showTree.value;try{localStorage.setItem('resonance.folderTreeVisible',String(showTree.value))}catch{}}

function setWidth(n){const max=Math.max(160,Math.min(520,(layout.value?.clientWidth||800)-280));treeWidth.value=Math.round(Math.max(160,Math.min(max,n)))}
function saveWidth(){try{localStorage.setItem('resonance.folderWidth',String(treeWidth.value))}catch{}}
function startResize(e){if(e.button!==0)return;drag={x:e.clientX,width:layout.value?.querySelector('.tree')?.getBoundingClientRect().width||treeWidth.value};e.currentTarget.setPointerCapture(e.pointerId)}
function moveResize(e){if(drag)setWidth(drag.width+e.clientX-drag.x)}
function stopResize(){if(drag){drag=null;saveWidth()}}
function keyResize(e){if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;e.preventDefault();setWidth(e.key==='Home'?160:e.key==='End'?520:treeWidth.value+(e.key==='ArrowLeft'?-16:16));saveWidth()}
return {layout,treeWidth,showTree,toggleTree,startResize,moveResize,stopResize,keyResize}
}
