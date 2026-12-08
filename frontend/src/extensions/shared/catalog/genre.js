export function defaultGenres(options){
  const first=options.find(v=>!['music','ミュージック'].includes(v.trim().normalize('NFC').toLowerCase()))
  return first?[first]:[]
}
