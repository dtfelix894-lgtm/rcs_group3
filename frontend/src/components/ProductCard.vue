<template>
  <article
    @mouseenter="prefetchProduct(item.item_id)"
    class="bg-white border border-[#E7E7E7] rounded-[4px] flex overflow-hidden hover:shadow-md transition-shadow duration-150"
    :class="[
      compact ? 'w-[196px] sm:w-[214px] shrink-0 flex-col' : viewMode === 'list' ? 'w-full flex-col sm:flex-row' : 'w-full flex-col',
    ]"
  >
    <!-- 商品图区（Amazon 招牌 #F7F7F7 衬底 + 平滑淡入） -->
    <router-link
      :to="`/product/${item.item_id}`"
      class="relative block bg-[#F7F7F7] overflow-hidden group shrink-0"
      :class="viewMode === 'list' && !compact ? 'w-full sm:w-44 md:w-48 aspect-square sm:aspect-auto sm:min-h-[176px]' : 'w-full aspect-square'"
    >
      <img
        :src="imgSrc"
        @load="imgLoaded = true"
        @error="handleImgError"
        loading="lazy"
        :alt="item.title"
        class="w-full h-full object-contain p-3.5 transition-all duration-300 group-hover:scale-[1.03]"
        :class="imgLoaded ? 'opacity-100' : 'opacity-0'"
      />
      <span
        v-if="rankBadge"
        class="amz-ribbon absolute top-2 left-0 shadow-sm"
      >
        {{ rankBadge }}
      </span>
      <span
        v-else-if="item.sub_category"
        class="absolute top-2 left-2 text-[11px] px-1.5 py-0.5 rounded bg-white/90 text-[#565959] border border-[#E7E7E7]"
      >
        {{ item.sub_category }}
      </span>

      <!-- 对比复选框 -->
      <label
        @click.stop
        class="absolute top-2 right-2 inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-white/95 border border-[#D5D9D9] text-[10px] text-[#0F1111] cursor-pointer hover:border-[#FF9900] shadow-sm"
        title="加入横向对比（最多4件）"
      >
        <input
          type="checkbox"
          :checked="checkedCompare"
          @change="toggleCompare(item)"
          class="w-3 h-3 accent-[#007185] cursor-pointer"
        />
        <span>对比</span>
      </label>
    </router-link>

    <!-- 商品信息区 -->
    <div class="p-3 flex flex-col flex-1 min-w-0">
      <!-- 品牌 + 功效标签（最多 2 个） -->
      <div v-if="item.brand || item.tags?.length" class="flex items-center flex-wrap gap-1 mb-1">
        <span
          v-if="item.brand"
          class="px-1.5 py-0.5 rounded bg-[#F0F2F2] text-[#0F1111] text-[10px] font-semibold truncate max-w-[110px]"
          :title="item.brand"
        >
          {{ item.brand }}
        </span>
        <span
          v-for="tag in (item.tags || []).slice(0, 2)"
          :key="'tg-' + tag"
          class="px-1.5 py-0.5 rounded bg-[#E6F4F7] text-[#007185] text-[10px]"
        >
          {{ tag }}
        </span>
      </div>

      <router-link
        :to="`/product/${item.item_id}`"
        class="text-[14px] leading-[1.35] text-[#0F1111] hover:text-[#C7511F] line-clamp-2 font-normal"
        :class="viewMode === 'list' && !compact ? 'min-h-0 text-[15px] font-medium' : 'min-h-[2.4rem]'"
        :title="item.title"
      >
        {{ primaryTitle(item) }}
      </router-link>
      <p
        v-if="titleLang === 'bi' && item.title_zh && item.title_zh !== item.title"
        class="text-[11px] text-[#565959] truncate mt-0.5"
        :title="item.title"
      >
        {{ item.title }}
      </p>

      <div class="mt-1.5">
        <StarRating :rating="item.avg_rating" :count="item.rating_num" />
      </div>

      <div class="mt-1.5 flex items-center justify-between gap-2">
        <PriceTag :price="item.price" />
        <span v-if="item.hot_score != null && showHotScore" class="text-[11px] text-[#565959]">
          热度 {{ Number(item.hot_score).toFixed(2) }}
        </span>
      </div>

      <!-- 轻量推荐解释标签 (reason_tags) -->
      <div v-if="showReason && item.reason_tags?.length" class="mt-1.5 flex flex-wrap gap-1">
        <span
          v-for="rt in item.reason_tags.slice(0, 3)"
          :key="'rt-' + rt"
          class="px-1.5 py-0.5 rounded bg-[#FEF8F2] text-[#8D4B00] border border-[#F5DFC2] text-[10px]"
        >
          {{ rt }}
        </span>
      </div>

      <!-- 推荐理由说明 + 一键不感兴趣 -->
      <div
        v-if="showReason && displayReason(item)"
        class="mt-2 pt-2 border-t border-dashed border-[#E7E7E7]"
      >
        <div
          class="text-[11px] leading-snug px-2 py-1 rounded-[3px]"
          :class="reasonToneClass"
        >
          {{ displayReason(item) }}
        </div>
        <div v-if="showDismiss" class="mt-1 flex justify-end">
          <button
            type="button"
            @click.stop="emit('dismiss', item)"
            class="text-[10px] text-[#767676] hover:text-[#C40000] hover:underline px-1 py-0.5 transition-colors"
            title="隐藏该商品，并降低同品牌及相似商品推荐权重"
            aria-label="不感兴趣，减少此类推荐"
          >
            ✕ 不感兴趣
          </button>
        </div>
      </div>

      <!-- 快捷加购（带绿色勾选微反馈） -->
      <div
        v-if="showAddCart"
        class="mt-auto pt-2.5 flex items-center gap-2"
        :class="viewMode === 'list' && !compact ? 'sm:max-w-[200px]' : 'w-full'"
      >
        <button
          type="button"
          @click.stop="handleAddCart"
          class="w-full"
        >
          <span
            class="block w-full py-1.5 rounded-full text-xs font-medium text-center transition-colors"
            :class="
              justAdded
                ? 'bg-[#067D62] text-white border border-[#067D62]'
                : 'amz-btn-yellow'
            "
          >
            {{ justAdded ? '✓ 已加入购物车' : '加入购物车' }}
          </span>
        </button>
      </div>
    </div>
  </article>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import PriceTag from './PriceTag.vue'
import StarRating from './StarRating.vue'
import {
  addToCart,
  displayReason,
  isInCompare,
  PLACEHOLDER_IMG,
  prefetchProduct,
  primaryTitle,
  titleLang,
  toggleCompare,
} from '../stores/appStore'

const props = defineProps({
  item: { type: Object, required: true },
  compact: { type: Boolean, default: false },
  viewMode: { type: String, default: 'grid' },
  showReason: { type: Boolean, default: false },
  showDismiss: { type: Boolean, default: false },
  showAddCart: { type: Boolean, default: false },
  showHotScore: { type: Boolean, default: false },
  rankBadge: { type: String, default: '' },
})

const emit = defineEmits(['dismiss'])

const reasonToneClass = computed(() => {
  const txt = displayReason(props.item)
  if (txt.startsWith('🛒')) return 'bg-[#FFF7E6] text-[#9A4B00] border border-[#F5D29A]'
  if (txt.startsWith('👀')) return 'bg-[#EEF8FA] text-[#00667A] border border-[#BEE3EC]'
  if (txt.startsWith('💖')) return 'bg-[#FFF0F4] text-[#A61B4D] border border-[#F7C6D6]'
  if (txt.startsWith('🛍️')) return 'bg-[#EDF9F4] text-[#066B53] border border-[#BCE5D4]'
  if (txt.startsWith('🎯')) return 'bg-[#FFF5EE] text-[#C7511F] border border-[#FAD8C4]'
  if (txt.startsWith('💡') || txt.startsWith('⭐')) return 'bg-[#F0F8FF] text-[#007185] border border-[#CFE7F0]'
  return 'bg-[#FEF8F2] text-[#8D4B00] border border-[#F5DFC2]'
})

const imgLoaded = ref(false)
const imgFailed = ref(false)
const justAdded = ref(false)
let addTimer = null

const imgSrc = computed(() => {
  if (imgFailed.value || !props.item?.image_url) return PLACEHOLDER_IMG
  return props.item.image_url
})

const checkedCompare = computed(() => isInCompare(props.item?.item_id))

watch(
  () => props.item?.image_url,
  () => {
    imgLoaded.value = false
    imgFailed.value = false
  }
)

function handleImgError() {
  imgFailed.value = true
  imgLoaded.value = true
}

function handleAddCart() {
  addToCart(props.item, 1)
  justAdded.value = true
  if (addTimer) clearTimeout(addTimer)
  addTimer = setTimeout(() => {
    justAdded.value = false
  }, 1200)
}

onBeforeUnmount(() => {
  if (addTimer) clearTimeout(addTimer)
})
</script>
