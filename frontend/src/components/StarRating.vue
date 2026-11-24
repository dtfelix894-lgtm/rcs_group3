<template>
  <div class="inline-flex items-center gap-1.5 text-xs">
    <div class="inline-flex items-center" :title="`${Number(rating || 0).toFixed(1)} / 5.0`">
      <svg
        v-for="idx in 5"
        :key="idx"
        class="w-3.5 h-3.5 shrink-0"
        viewBox="0 0 20 20"
      >
        <defs v-if="starType(idx) === 'half'">
          <linearGradient :id="`half-${uid}-${idx}`">
            <stop offset="50%" stop-color="#DE7921" />
            <stop offset="50%" stop-color="#E5E7EB" />
          </linearGradient>
        </defs>
        <path
          d="M10 1.5l2.57 5.21 5.75.84-4.16 4.05.98 5.73L10 14.62l-5.14 2.71.98-5.73L1.68 7.55l5.75-.84L10 1.5z"
          :fill="
            starType(idx) === 'full'
              ? '#DE7921'
              : starType(idx) === 'half'
              ? `url(#half-${uid}-${idx})`
              : '#E5E7EB'
          "
          stroke="#C76A15"
          stroke-width="0.6"
        />
      </svg>
    </div>
    <span v-if="showNumeric" class="text-[#0F1111] font-medium">{{ Number(rating || 0).toFixed(1) }}</span>
    <span v-if="count != null" class="text-[#007185] hover:text-[#C7511F]">
      {{ fmtNum(count) }}
    </span>
  </div>
</template>

<script setup>
import { fmtNum } from '../stores/appStore'

const props = defineProps({
  rating: { type: Number, default: 0 },
  count: { type: Number, default: null },
  showNumeric: { type: Boolean, default: false },
})

const uid = Math.random().toString(36).slice(2, 8)

function starType(idx) {
  const r = Number(props.rating || 0)
  if (r >= idx - 0.2) return 'full'
  if (r >= idx - 0.7) return 'half'
  return 'empty'
}
</script>
