<template>
  <span v-if="price != null" class="inline-flex items-baseline text-[#0F1111] select-none">
    <span class="text-xs font-normal self-start mt-0.5">$</span>
    <span :class="size === 'lg' ? 'text-[28px] leading-none font-medium' : 'text-[21px] leading-none font-medium'">{{ whole }}</span>
    <span class="text-xs font-normal self-start mt-0.5">{{ frac }}</span>
  </span>
  <span v-else class="text-xs text-[#565959]">暂无报价</span>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  price: { type: [Number, String], default: null },
  size: { type: String, default: 'md' },
})

const formatted = computed(() => {
  if (props.price == null) return ['0', '00']
  const num = Number(props.price)
  if (Number.isNaN(num)) return ['0', '00']
  return num.toFixed(2).split('.')
})

const whole = computed(() => formatted.value[0])
const frac = computed(() => formatted.value[1])
</script>
