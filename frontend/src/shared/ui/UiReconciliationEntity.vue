<script setup>
defineProps({
  title:{type:String,default:''},
  subtitle:{type:String,default:''},
  detail:{type:String,default:''},
  badges:{type:Array,default:()=>[]},
  rows:{type:Array,default:()=>[]},
})
</script>
<template>
  <div class="ui-reconciliation-entity">
    <div class="ui-reconciliation-identity">
      <slot name="cover"/>
      <div>
        <strong>{{title||'—'}}</strong>
        <small v-if="subtitle">{{subtitle}}</small>
        <small v-if="detail">{{detail}}</small>
      </div>
    </div>
    <div v-if="badges.length" class="ui-reconciliation-badges">
      <span v-for="badge in badges" :key="badge.key" class="ui-reconciliation-badge">
        <strong>{{badge.value}}</strong><small v-if="badge.label">{{badge.label}}</small>
      </span>
    </div>
    <dl v-if="rows.length" class="ui-reconciliation-data">
      <template v-for="(row,index) in rows" :key="row.key||index">
        <dt>{{row.label}}</dt>
        <dd :class="{'ui-reconciliation-path':row.path}" :title="row.path?row.value:undefined">
          <span v-if="row.badge" class="ui-reconciliation-badge"><strong>{{row.value??'—'}}</strong></span>
          <template v-else>{{row.value??'—'}}</template>
        </dd>
      </template>
    </dl>
  </div>
</template>
