// Playback presentation only: each saved Credits group remains intact in metadata.
export function trackCreditRows(details){
  const c=details?.credits
  const detailed=details?.track_meta?.meta?.credits||{}
  return [
    ['Primary Artist',c?.primary_artist],
    ['Composer',detailed.Composer?.length?detailed.Composer:c?.composer],
    ['Lyricist',c?.lyricist],
    ['Arranger',c?.arranger],
    ['Producer',c?.producer],
    ...Object.entries(detailed).filter(([role])=>role!=='Composer'),
    ['Record Label',c?.record_label],
    ['Copyright',c?.copyright]
  ].filter(([,values])=>values?.length)
}
