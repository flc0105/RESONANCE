import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import {fileURLToPath} from 'node:url'
export default defineConfig({plugins:[vue()],server:{fs:{allow:[fileURLToPath(new URL('.',import.meta.url)),fileURLToPath(new URL('../contracts',import.meta.url)),fileURLToPath(new URL('../backend/extensions/catalog/presets',import.meta.url))]},proxy:{'/api':'http://127.0.0.1:8080'}}})
