<script setup>
defineProps({
  count: {type: [String, Number], default: null},
  countUnit: {type: String, default: ''}
})
</script>
<template>
  <div class="ui-page-heading">
    <div class="ui-page-heading-copy">
      <div v-if="$slots.eyebrow" class="eyebrow"><slot name="eyebrow"/></div>
      <div class="track-heading-line">
        <h1><slot name="title"/></h1>
        <span v-if="count!==null&&count!==undefined&&count!==''" class="track-heading-count">{{count}} {{countUnit}}</span>
      </div>
      <p v-if="$slots.subtitle"><slot name="subtitle"/></p>
    </div>
    <div v-if="$slots.actions" class="ui-page-heading-actions"><slot name="actions"/></div>
  </div>
</template>
