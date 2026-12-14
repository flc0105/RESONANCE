import test from 'node:test'
import assert from 'node:assert/strict'
import {src,script,instantiate,ref,computed} from '../fixtures/ui-action-fixture.mjs'

test('FLAC validation values retain order and distinguish alternatives',async()=>{
 const view=await src('extensions/mora_tag_validator/StructureValidation.vue'),info=await src('extensions/flac_manager/FileInformation.vue')
 const fn=new Function(view.slice(view.indexOf('function validationValue('),view.indexOf('</script>'))+'return validationValue')()
 assert.equal(fn({name:'Padding length',actual:8600,expected:[40,8604,8618,8648,8662]}),8600)
 assert.equal(fn({name:'Padding length',expected:[40,8604,8618]},true),'40 / 8604 / 8618')
 assert.equal(fn({name:'Tag structure',actual:['ARTIST','uuid1'],expected:['ARTIST','uuid1','uuid2']}),'ARTIST → uuid1')
 assert.equal(fn({name:'Tag structure',expected:[['ARTIST','uuid1'],['ARTIST','uuid2']]},true),'ARTIST → uuid1 / ARTIST → uuid2')
 assert.equal(fn({name:'Metadata block order',actual:[0,4,6,1]}),'0 → 4 → 6 → 1')
 assert.equal(fn({name:'Padding length',actual:0}),0)
 assert.equal(fn({name:'Padding length',actual:null}),'—')
 assert.match(view,/:class="c.passed===true\?'passed':c.passed===false\?'failed':'unknown'"/)
 assert.match(info,/passed:checks.verification.status==='verified',failed:checks.verification.status==='failed'/)
 assert.match(info,/@click="calculate\(false\)">计算校验和/)
})



test('FLAC validation displays failure details only and aligns PCM results',async()=>{
 const view=await src('extensions/mora_tag_validator/StructureValidation.vue'),info=await src('extensions/flac_manager/FileInformation.vue'),css=await src('extensions/flac_manager/manager.css')
 const manager=await src('extensions/flac_manager/FlacManagerView.vue'),host=await src('extensions/ExtensionHost.vue')
 assert.match(manager,/v-for="action in validationActions"[^>]+@click="openValidation\(action\)"/)
 assert.match(manager,/extensions\?\.actions\(FLAC_VALIDATION_MOUNT\)/);assert.doesNotMatch(manager,/Structure Validation|snapshot\.mora|validationOpen/)
 assert.match(host,/descriptionKey/)
 const section=view.slice(view.indexOf('<ul class="fm-validation">'),view.indexOf('</ul>',view.indexOf('<ul class="fm-validation">')))
 assert.match(section,/<li v-for="c in result.checks"/);assert.match(section,/class="fm-validation-heading"[\s\S]*c.passed===true\?'PASS':c.passed===false\?'FAIL':'N\/A'/)
 assert.match(section,/v-if="c.passed===false"[\s\S]*validationValue\(c\)[\s\S]*validationValue\(c,true\)/)
 assert.match(section,/v-if="c.passed===false"/)
 assert.match(info,/pcm/i)
})

