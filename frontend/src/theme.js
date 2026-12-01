import {ref,watch} from 'vue'
import dark from './dark.css?inline'
import light from './light.css?inline'
export const theme=ref(localStorage.getItem('resonance.theme')||'system')
export const coverBlur=ref(localStorage.getItem('resonance.coverBlur')==='true')
watch(coverBlur,value=>localStorage.setItem('resonance.coverBlur',String(value)))
const media=matchMedia('(prefers-color-scheme: dark)')
const style=document.createElement('style');style.id='resonance-theme';document.head.prepend(style)
function apply(){const mode=theme.value==='system'?(media.matches?'dark':'light'):theme.value;document.documentElement.dataset.theme=mode;style.textContent=mode==='light'?light:dark;localStorage.setItem('resonance.theme',theme.value);document.querySelector('meta[name=theme-color]').content=mode==='light'?'#f7f7f9':'#15181c'}
watch(theme,apply,{immediate:true});media.addEventListener('change',apply)
export function toggleTheme(){theme.value=document.documentElement.dataset.theme==='light'?'dark':'light'}
