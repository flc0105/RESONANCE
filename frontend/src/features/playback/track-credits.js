import {artistCreditParts} from '../library/artist-credit.js'
import {creditBrowseField} from '../library/browse-state.js'

function creditRow(role,values,field){
  return field?[role,values,field]:[role,values]
}

// Playback presentation only: each saved Credits group remains intact in metadata.
export function trackCreditRows(details,stats){
  const c=details?.credits
  const detailed=details?.track_meta?.meta?.credits||{}
  const targets=stats?.browseTargets
  const linkedArtist=c?.primary_artist?.join(' / ')===details?.albumartist&&artistCreditParts(details,true).some(part=>part.id)
  // Tag-derived labels are indexed by the effective album field.
  const labelField=targets?.[details?.record_label_origin]??targets?.['album.effective.record_label']
  return [
    creditRow('Primary Artist',c?.primary_artist,!linkedArtist&&targets?.['track.effective.primary_artist']),
    creditRow('Composer',c?.composer,targets?.['track.effective.composer']),
    ...Object.entries(detailed).filter(([role])=>role!=='Composer').map(([role,values])=>
      creditRow(role,values,creditBrowseField(stats?.creditBrowse,role))),
    creditRow('Record Label',c?.record_label,labelField),
    creditRow('Copyright',c?.copyright,targets?.['track.effective.copyright'])
  ].filter(([,values])=>values?.length)
}
