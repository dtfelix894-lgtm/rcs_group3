<template>
  <section class="bg-white p-4 md:p-5 border border-[#E7E7E7]">
    <div class="flex flex-wrap items-baseline justify-between gap-2 mb-3">
      <div class="flex flex-wrap items-baseline gap-2.5">
        <h2 class="text-[19px] md:text-[21px] font-bold text-[#0F1111]">{{ title }}</h2>
        <span v-if="subtitle" class="text-xs text-[#565959]">{{ subtitle }}</span>
      </div>
      <div class="flex items-center gap-3">
        <slot name="header-actions" />
        <router-link
          v-if="moreTo"
          :to="moreTo"
          class="text-xs md:text-[13px] text-[#007185] hover:text-[#C7511F] hover:underline whitespace-nowrap"
        >
          {{ moreLabel }}
        </router-link>
      </div>
    </div>

    <slot name="banner" />

    <div class="relative group">
      <!-- 左箭头 -->
      <button
        type="button"
        @click="scrollBy(-1)"
        aria-label="向左滚动"
        class="hidden md:flex items-center justify-center absolute left-1 top-1/2 -translate-y-1/2 z-10 w-10 h-20 bg-white/95 hover:bg-white border border-[#D5D9D9] rounded-[3px] shadow text-[#0F1111] opacity-90 group-hover:opacity-100 transition"
      >
        <svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="2.2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7" />
        </svg>
      </button>

      <!-- 横向商品列表 -->
      <div
        ref="trackRef"
        class="flex gap-3 overflow-x-auto amz-shelf-scroll pb-2.5 scroll-smooth"
      >
        <template v-if="loading && !items.length">
          <div
            v-for="n in 6"
            :key="n"
            class="w-[196px] sm:w-[214px] h-[320px] shrink-0 rounded-[4px] skeleton"
          />
        </template>
        <template v-else>
          <ProductCard
            v-for="(item, idx) in items"
            :key="item.item_id"
            :item="item"
            compact
            :show-reason="showReason"
            :show-dismiss="showDismiss"
            :show-add-cart="showAddCart"
            :rank-badge="topBadges && idx < 3 ? `热销 #${idx + 1}` : ''"
            @dismiss="emit('dismiss', $event)"
          />
        </template>
      </div>

      <!-- 右箭头 -->
      <button
        type="button"
        @click="scrollBy(1)"
        aria-label="向右滚动"
        class="hidden md:flex items-center justify-center absolute right-1 top-1/2 -translate-y-1/2 z-10 w-10 h-20 bg-white/95 hover:bg-white border border-[#D5D9D9] rounded-[3px] shadow text-[#0F1111] opacity-90 group-hover:opacity-100 transition"
      >
        <svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="2.2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7" />
        </svg>
      </button>
    </div>
  </section>
</template>

<script setup>
import { ref } from 'vue'
import ProductCard from './ProductCard.vue'

defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  items: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  moreTo: { type: [String, Object], default: null },
  moreLabel: { type: String, default: '查看更多' },
  showReason: { type: Boolean, default: false },
  showDismiss: { type: Boolean, default: false },
  showAddCart: { type: Boolean, default: false },
  topBadges: { type: Boolean, default: false },
})

const emit = defineEmits(['dismiss'])

const trackRef = ref(null)

function scrollBy(dir) {
  if (!trackRef.value) return
  trackRef.value.scrollBy({ left: dir * 660, behavior: 'smooth' })
}
</script>
