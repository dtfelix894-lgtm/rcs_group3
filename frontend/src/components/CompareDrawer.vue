<template>
  <Teleport to="body">
    <transition name="fade">
      <div
        v-if="compareDrawerOpen"
        role="dialog"
        aria-modal="true"
        aria-label="美妆商品横向对比"
        class="fixed inset-0 z-50 bg-black/60 flex items-end sm:items-center justify-center p-0 sm:p-4"
        @click.self="close"
      >
        <div class="bg-white w-full sm:max-w-5xl max-h-[90vh] sm:rounded-[6px] rounded-t-xl border border-[#D5D9D9] shadow-2xl flex flex-col overflow-hidden text-[#0F1111]">
          <!-- 顶栏 -->
          <div class="bg-[#232F3E] text-white px-5 py-3.5 flex items-center justify-between shrink-0">
            <div class="flex items-center gap-2.5">
              <span class="text-lg">⚖️</span>
              <div>
                <h3 class="text-base font-bold">美妆商品横向对比 ({{ displayList.length }} / 4)</h3>
                <p class="text-[11px] text-[#CCCCCC]">实时比对评分、价格、品牌、功效标签与综合热度</p>
              </div>
            </div>
            <div class="flex items-center gap-2">
              <button
                v-if="compareIds.length"
                type="button"
                @click="clearAndClose"
                class="px-3 py-1 rounded bg-white/10 hover:bg-white/20 text-xs text-white"
              >
                清空对比
              </button>
              <button
                type="button"
                @click="close"
                aria-label="关闭对比抽屉"
                class="w-8 h-8 rounded-full hover:bg-white/15 flex items-center justify-center text-lg"
              >
                ✕
              </button>
            </div>
          </div>

          <!-- 主体表格区 -->
          <div class="flex-1 overflow-auto p-4 sm:p-5">
            <div v-if="compareLoading && !displayList.length" class="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div v-for="n in 3" :key="'cmp-sk-' + n" class="h-64 rounded skeleton" />
            </div>

            <div
              v-else-if="compareError && !displayList.length"
              class="py-12 text-center border border-[#FAD8C4] bg-[#FFF5EE] rounded p-6"
            >
              <div class="text-sm font-bold text-[#C7511F]">对比数据加载失败</div>
              <p class="text-xs text-[#565959] mt-1">{{ compareError }}</p>
              <button
                type="button"
                @click="loadCompareProducts"
                class="amz-btn-yellow mt-3 px-4 py-1.5 rounded-[7px] text-xs font-medium"
              >
                重试加载
              </button>
            </div>

            <div v-else-if="!displayList.length" class="py-14 text-center text-sm text-[#565959]">
              当前暂无对比商品，请在商品卡片上勾选「对比」添加 2~4 件商品。
            </div>

            <div v-else class="overflow-x-auto">
              <table class="w-full min-w-[640px] border-collapse text-xs sm:text-[13px]">
                <thead>
                  <tr class="border-b border-[#E7E7E7]">
                    <th class="w-28 sm:w-32 text-left py-3 px-2.5 text-[#565959] font-semibold bg-[#F7F7F7] align-top">
                      对比维度
                    </th>
                    <th
                      v-for="p in displayList"
                      :key="'cmp-h-' + p.item_id"
                      class="p-3 text-left align-top border-l border-[#E7E7E7] min-w-[170px] max-w-[230px]"
                    >
                      <div class="flex justify-end mb-1">
                        <button
                          type="button"
                          @click="removeCompareId(p.item_id)"
                          class="text-[11px] text-[#565959] hover:text-[#C40000]"
                        >
                          ✕ 移除
                        </button>
                      </div>
                      <router-link
                        :to="`/product/${p.item_id}`"
                        @click="close"
                        class="block bg-[#F7F7F7] rounded p-2 h-28 flex items-center justify-center mb-2"
                      >
                        <img
                          :src="p.image_url"
                          @error="onImgError"
                          :alt="p.title"
                          class="max-h-full max-w-full object-contain"
                        />
                      </router-link>
                      <router-link
                        :to="`/product/${p.item_id}`"
                        @click="close"
                        class="font-medium text-[#007185] hover:text-[#C7511F] hover:underline line-clamp-2 leading-snug"
                      >
                        {{ primaryTitle(p) }}
                      </router-link>
                    </th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-[#E7E7E7]">
                  <tr>
                    <td class="py-2.5 px-2.5 font-semibold text-[#565959] bg-[#F7F7F7]">价格</td>
                    <td
                      v-for="p in displayList"
                      :key="'cmp-pr-' + p.item_id"
                      class="py-2.5 px-3 border-l border-[#E7E7E7]"
                      :class="isLowestPrice(p) ? 'bg-[#F0FDF4]' : ''"
                    >
                      <div class="flex items-center gap-2 flex-wrap">
                        <PriceTag :price="p.price" />
                        <span
                          v-if="isLowestPrice(p)"
                          class="px-1.5 py-0.5 rounded bg-[#067D62] text-white text-[10px]"
                        >
                          价格最优
                        </span>
                      </div>
                    </td>
                  </tr>
                  <tr>
                    <td class="py-2.5 px-2.5 font-semibold text-[#565959] bg-[#F7F7F7]">综合评分</td>
                    <td
                      v-for="p in displayList"
                      :key="'cmp-rt-' + p.item_id"
                      class="py-2.5 px-3 border-l border-[#E7E7E7]"
                      :class="isHighestRating(p) ? 'bg-[#FEF8F2]' : ''"
                    >
                      <div class="flex items-center gap-1.5 flex-wrap">
                        <StarRating :rating="p.avg_rating" :count="p.rating_num" show-numeric />
                        <span
                          v-if="isHighestRating(p)"
                          class="px-1.5 py-0.5 rounded bg-[#E47911] text-white text-[10px]"
                        >
                          最高评分
                        </span>
                      </div>
                    </td>
                  </tr>
                  <tr>
                    <td class="py-2.5 px-2.5 font-semibold text-[#565959] bg-[#F7F7F7]">品牌</td>
                    <td
                      v-for="p in displayList"
                      :key="'cmp-br-' + p.item_id"
                      class="py-2.5 px-3 border-l border-[#E7E7E7]"
                    >
                      <span v-if="p.brand" class="px-2 py-0.5 rounded bg-[#F0F2F2] text-[#0F1111] font-medium">
                        {{ p.brand }}
                      </span>
                      <span v-else class="text-[#888C8C]">未标注品牌</span>
                    </td>
                  </tr>
                  <tr>
                    <td class="py-2.5 px-2.5 font-semibold text-[#565959] bg-[#F7F7F7]">美妆品类</td>
                    <td
                      v-for="p in displayList"
                      :key="'cmp-cat-' + p.item_id"
                      class="py-2.5 px-3 border-l border-[#E7E7E7]"
                    >
                      {{ p.sub_category || '—' }}
                    </td>
                  </tr>
                  <tr>
                    <td class="py-2.5 px-2.5 font-semibold text-[#565959] bg-[#F7F7F7]">功效标签</td>
                    <td
                      v-for="p in displayList"
                      :key="'cmp-tg-' + p.item_id"
                      class="py-2.5 px-3 border-l border-[#E7E7E7]"
                    >
                      <div v-if="p.tags?.length" class="flex flex-wrap gap-1">
                        <span
                          v-for="t in p.tags.slice(0, 5)"
                          :key="t"
                          class="px-1.5 py-0.5 rounded bg-[#E6F4F7] text-[#007185] text-[11px]"
                        >
                          {{ t }}
                        </span>
                      </div>
                      <span v-else class="text-[#888C8C]">暂无标签</span>
                    </td>
                  </tr>
                  <tr>
                    <td class="py-2.5 px-2.5 font-semibold text-[#565959] bg-[#F7F7F7]">贝叶斯热度</td>
                    <td
                      v-for="p in displayList"
                      :key="'cmp-hot-' + p.item_id"
                      class="py-2.5 px-3 border-l border-[#E7E7E7] font-mono"
                    >
                      {{ p.hot_score != null ? Number(p.hot_score).toFixed(4) : '—' }}
                    </td>
                  </tr>
                  <tr>
                    <td class="py-3 px-2.5 font-semibold text-[#565959] bg-[#F7F7F7]">快捷操作</td>
                    <td
                      v-for="p in displayList"
                      :key="'cmp-act-' + p.item_id"
                      class="py-3 px-3 border-l border-[#E7E7E7]"
                    >
                      <div class="flex flex-col gap-1.5">
                        <button
                          type="button"
                          @click="addToCart(p, 1)"
                          class="amz-btn-yellow w-full py-1.5 rounded-full text-xs font-medium"
                        >
                          加入购物车
                        </button>
                        <router-link
                          :to="`/product/${p.item_id}`"
                          @click="close"
                          class="block text-center py-1 rounded-full border border-[#D5D9D9] hover:bg-[#F7F7F7] text-xs text-[#007185]"
                        >
                          查看详情 ›
                        </router-link>
                      </div>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </transition>
  </Teleport>
</template>

<script setup>
import { computed, onBeforeUnmount, watch } from 'vue'
import PriceTag from './PriceTag.vue'
import StarRating from './StarRating.vue'
import {
  addToCart,
  clearCompare,
  compareDrawerOpen,
  compareError,
  compareIds,
  compareLoading,
  compareProducts,
  loadCompareProducts,
  onImgError,
  popOverlay,
  primaryTitle,
  pushOverlay,
  removeCompareId,
} from '../stores/appStore'

let overlayHeld = false

const displayList = computed(() => compareProducts.value)

const lowestPrice = computed(() => {
  const prices = displayList.value
    .map((p) => (p.price != null ? Number(p.price) : null))
    .filter((v) => v != null && !Number.isNaN(v))
  return prices.length > 1 ? Math.min(...prices) : null
})

const highestRating = computed(() => {
  const ratings = displayList.value
    .map((p) => (p.avg_rating != null ? Number(p.avg_rating) : null))
    .filter((v) => v != null && !Number.isNaN(v))
  return ratings.length > 1 ? Math.max(...ratings) : null
})

function isLowestPrice(p) {
  return lowestPrice.value != null && p.price != null && Number(p.price) === lowestPrice.value
}

function isHighestRating(p) {
  return highestRating.value != null && p.avg_rating != null && Number(p.avg_rating) === highestRating.value
}

function close() {
  compareDrawerOpen.value = false
}

function clearAndClose() {
  clearCompare()
  compareDrawerOpen.value = false
}

watch(compareDrawerOpen, (open) => {
  if (open && !overlayHeld) {
    pushOverlay()
    overlayHeld = true
  } else if (!open && overlayHeld) {
    popOverlay()
    overlayHeld = false
  }
})

watch(
  () => compareIds.value.length,
  (len) => {
    if (compareDrawerOpen.value && len === 0) {
      compareDrawerOpen.value = false
    }
  }
)

onBeforeUnmount(() => {
  if (overlayHeld) {
    popOverlay()
    overlayHeld = false
  }
})
</script>
