import {readFeatureSource,featureScript} from './feature-page-fixture.mjs'
import {trackAlbumTarget,trackArtistTargets} from '../../../frontend/src/features/library/track-navigation.js'
import {albumFields,trackFields} from '../../../frontend/src/features/metadata/metadata-fields.js'
export const src=readFeatureSource
export const script=featureScript
export const instantiate=(text,args,result)=>{if(text.includes('const associationActions=')&&!args.useExtensions)args={useExtensions:()=>null,...args};return new Function('albumFields','trackFields','trackAlbumTarget','trackArtistTargets',...Object.keys(args),script(text)+'\nreturn '+result)(albumFields,trackFields,trackAlbumTarget,trackArtistTargets,...Object.values(args))}
export const ref=value=>({value}),computed=fn=>({get value(){return fn()}})

