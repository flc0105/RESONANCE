import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {displayTrackDate,trackInfoFields} from '../frontend/src/features/playback/track-info.js'

test('date fallback preserves full original values and case-insensitive aliases',()=>{
 const cases=[
  [[['YEAR','2020'],['dAtE','2024-03-15']],'2024-03-15'],
  [[['DATE',''],['DATE','2024年3月15日']],'2024年3月15日'],
  [[['DATE','Unknown'],['RELEASEDATE','2022-09-30'],['YEAR','2020']],'2022-09-30'],
  [[['DATE','0000'],['YEAR','2019']],'2019'],
  [[['ORIGINALDATE','2018-01-03']],'2018-01-03'],
  [[['ORIGINALYEAR','2017']],'2017'],
  [[['©day','2021-02-05']],'2021-02-05'],
  [[['TDRL','2016-08']],'2016-08'],
  [[['TDOR','2015']],'2015'],
  [[['release_date','2014/01/02']],'2014/01/02'],
  [[['DATE','unknown']],''],
 ]
 for(const [tags,expected] of cases){const original=JSON.stringify(tags);assert.equal(displayTrackDate({tags}),expected);assert.equal(JSON.stringify(tags),original)}
 assert.equal(displayTrackDate({date:'2013-10-02'}),'2013-10-02')
})
test('basic track fields are Chinese, omit disc and track and retain stored FLAC fields',()=>{
 const track={title:'A',artist:'B',album:'C',albumartist:'D',date:'2024',disc:1,track:2,source:'AMZ',codec:'FLAC',bits:24,rate:96000,channels:2,bitrate:2000000,duration:125,size:1048576,rel:'A/01.flac',audio_md5:'0123456789abcdef0123456789abcdef',vendor:'Test vendor'}
 const fields=trackInfoFields(track,3)
 assert.deepEqual(Object.keys(fields),['曲名','艺术家','专辑','专辑艺术家','日期','播放次数','音源','编码','位深','采样率','声道','码率','时长','文件大小','路径','原始音频 MD5','厂商字符串'])
 assert.equal(fields['原始音频 MD5'],track.audio_md5);assert.equal(fields['厂商字符串'],'Test vendor');assert.equal(fields['文件大小'],'1.00 MiB');assert.equal(fields['时长'],'2:05');assert.equal(fields['播放次数'],3)
 assert.equal(trackInfoFields({...track,audio_md5:'0'.repeat(32)})['原始音频 MD5'],'未写入')
 assert.equal(trackInfoFields({codec:'FLAC'})['原始音频 MD5'],undefined)
 assert.equal(trackInfoFields({codec:'AAC',audio_md5:track.audio_md5})['原始音频 MD5'],track.audio_md5)
 assert.ok(!('原始音频 MD5' in trackInfoFields({codec:'AAC'})))
 assert.deepEqual(trackInfoFields(null),{})
})
test('info view preserves original tag rows and removes read-only decoration',()=>{
 const view=readFileSync(new URL('../frontend/src/features/playback/PlaybackView.vue',import.meta.url),'utf8'),panel=readFileSync(new URL('../frontend/src/features/playback/components/TrackInfoPanel.vue',import.meta.url),'utf8')
 assert.match(panel,/class="panel-title">基础元数据<\/div>/)
 assert.match(panel,/class="panel-title">原始标签<\/div>/)
 assert.match(panel,/v-for="\(row,i\) in details.tags" :key="i"><dt>\{\{row\[0\]\}\}<\/dt><dd>\{\{row\[1\]\}\}/)
 assert.match(view,/trackInfoFields\(t.value,l.counts\[t.value\?\.id\]\|\|0\)/)
 assert.doesNotMatch(view+panel,/只读索引|基础元数据 · 只读|localOutputReader/)
})

test('Composer, Lyricist and Genre are shared extended metadata and leave original tag rows untouched',()=>{
 const track={tags:[['COMPOSER','Old']],track_meta:{meta:{composer:['A','B'],lyricist:['C','D'],genre:['Rock']},sources:{composer:'apple',lyricist:'mora',genre:'apple'}}}
 assert.equal(trackInfoFields(track).Composer,'A、B');assert.equal(trackInfoFields(track).Lyricist,'C、D');assert.equal(trackInfoFields(track).Genre,'Rock');assert.deepEqual(track.tags,[['COMPOSER','Old']])
 assert.ok(!('Composer' in trackInfoFields({...track,track_meta:{meta:{composer:[]}}})))
})

test('ISRC and track copyright appear in info without changing original tags',()=>{
 const track={tags:[['ISRC','JPABC2512345']],track_meta:{meta:{isrc:['JPABC2512345'],copyright:['℗ A & B']}}}
 assert.equal(trackInfoFields(track).ISRC,'JPABC2512345');assert.equal(trackInfoFields(track).Copyright,'℗ A & B');assert.deepEqual(track.tags,[['ISRC','JPABC2512345']])
})


test('track release date remains separate from original date and Producer appears in Info',()=>{
 const t={tags:[['DATE','2022-01-01']],track_meta:{meta:{producer:['A','B'],release_date:['2019-07-10']}}}
 const fields=trackInfoFields(t);assert.equal(fields['日期'],'2022-01-01');assert.equal(fields['Release Date'],'2019-07-10');assert.equal(fields.Producer,'A、B')
 assert.ok(!('Release Date' in trackInfoFields({date:'2022'})))
})
