// Shared presentation order; persisted keys and action IDs remain unchanged.
export const albumFields=[
  {key:'description',label:'专辑介绍'},
  {key:'release_date',label:'专辑发行日期'},
  {key:'copyright',label:'版权'},
  {key:'record_label',label:'唱片公司'},
  {key:'genre',label:'流派'},
  {key:'release_type',label:'发行类别'},
]
export const trackFields=[
  {key:'release_date',label:'发行日期',action:'track_release_date'},
  {key:'isrc',label:'ISRC',action:'isrc'},
  {key:'copyright',label:'版权',action:'track_copyright'},
  {key:'composer',label:'作曲',action:'composer'},
  {key:'lyricist',label:'作词',action:'lyricist'},
  {key:'arranger',label:'编曲',action:'arranger'},
  {key:'producer',label:'制作人',action:'producer'},
  {key:'genre',label:'流派',action:'track_genre'},
]
export const metadataFields={album:albumFields,track:trackFields}
