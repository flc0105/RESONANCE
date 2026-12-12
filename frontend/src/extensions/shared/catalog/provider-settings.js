export const providerSettings=Object.fromEntries(Object.entries(import.meta.glob('./providers/*/index.js',{eager:true,import:'default'})).map(([path,entry])=>[path.split('/')[2],entry]))
