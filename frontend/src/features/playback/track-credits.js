// Playback presentation only: each saved Credits group remains intact in metadata.
export function trackCreditRows(details,browseTargets){
  const c=details?.credits
  const detailed=details?.track_meta?.meta?.credits||{}
  // Tag-derived labels are indexed by the effective album field.
  const labelField=browseTargets?.[details?.record_label_origin]??browseTargets?.['album.effective.record_label']
  const labelRow=['Record Label',c?.record_label]
  if(labelField)labelRow.push(labelField)
  return [
    ['Primary Artist',c?.primary_artist],
    ['Composer',c?.composer],
    ...Object.entries(detailed).filter(([role])=>role!=='Composer'),
    labelRow,
    ['Copyright',c?.copyright]
  ].filter(([,values])=>values?.length)
}
