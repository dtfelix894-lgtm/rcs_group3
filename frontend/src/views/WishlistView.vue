<template>
  <div class="max-w-[1440px] mx-auto px-3 sm:px-5 py-5 min-h-[70vh]">
    <div class="bg-white border border-[#E7E7E7] p-5 md:p-6">
      <div class="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-[#E7E7E7]">
        <div>
          <h1 class="text-2xl font-medium text-[#0F1111]">我的心愿单与美妆足迹</h1>
          <p class="text-xs text-[#565959] mt-1">
            当前账号：<b>{{ currentUser?.username || currentUserId }}</b> · 共记录 <b>{{ history.total }}</b> 条评价与收藏行为
          </p>
        </div>

        <div class="flex items-center gap-2 flex-wrap">
          <button
            v-if="authUser"
            type="button"
            @click="prefModalOpen = true"
            class="px-3.5 py-1.5 rounded-[7px] border border-[#D5D9D9] bg-[#F7F7F7] hover:bg-[#EAEDED] text-xs font-medium"
          >
            🎯 编辑兴趣偏好
          </button>
          <button
            v-if="isMyAccount || isColdStartAccount"
            type="button"
            @click="onReset"
            class="px-3.5 py-1.5 rounded-[7px] border border-[#FAD8C4] bg-[#FFF5EE] hover:bg-[#FFE9D9] text-[#C7511F] text-xs font-medium"
          >
            ↺ 清空行为重置冷启动
          </button>
        </div>
      </div>

      <!-- Tab 切换 -->
      <div class="mt-4 flex flex-wrap gap-2 border-b border-[#E7E7E7] pb-3 text-sm">
        <button
          v-for="t in tabs"
          :key="t.key"
          type="button"
          @click="activeTab = t.key"
          class="px-4 py-1.5 rounded-full text-xs font-medium transition"
          :class="activeTab === t.key ? 'bg-[#232F3E] text-white' : 'bg-[#F0F2F2] text-[#0F1111] hover:bg-[#E3E6E6]'"
        >
          {{ t.label }}
        </button>
      </div>

      <!-- 列表内容 -->
      <div v-if="loading" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 mt-5">
        <div v-for="n in 6" :key="n" class="h-32 rounded skeleton" />
      </div>

      <div v-else-if="!filteredItems.length" class="py-16 text-center">
        <div class="text-base font-bold text-[#0F1111]">暂无记录</div>
        <p class="text-xs text-[#565959] mt-1">在商品详情页点击「加入心愿单」或进行星级评价，记录就会出现在这里</p>
        <router-link to="/search?sort=hot" class="amz-btn-yellow inline-block mt-4 px-5 py-1.5 rounded-[7px] text-xs font-medium">
          去逛逛美妆热销榜
        </router-link>
      </div>

      <div v-else class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 mt-5">
        <div
          v-for="h in filteredItems"
          :key="'wl-' + h.item_id"
          class="border border-[#E7E7E7] rounded-[4px] p-3.5 flex gap-3 hover:shadow-sm transition"
        >
          <router-link
            :to="`/product/${h.item_id}`"
            class="w-24 h-24 bg-[#F7F7F7] p-2 shrink-0 flex items-center justify-center"
          >
            <img :src="h.image_url" @error="onImgError" class="max-w-full max-h-full object-contain" />
          </router-link>

          <div class="flex-1 min-w-0 flex flex-col">
            <router-link
              :to="`/product/${h.item_id}`"
              class="text-[13px] font-medium text-[#0F1111] hover:text-[#C7511F] line-clamp-2 leading-snug"
            >
              {{ primaryTitle(h) }}
            </router-link>
            <div class="mt-1 flex items-center gap-2 text-xs">
              <template v-if="h.user_rating != null">
                <StarRating :rating="h.user_rating" />
                <span class="text-[#565959]">{{ h.user_rating }} 星</span>
              </template>
              <span
                v-else
                class="px-1.5 py-0.5 rounded bg-[#F0F2F2] text-[#565959] text-[10px] border border-[#D5D9D9]"
              >
                {{ h.user_action === 'cart' ? '已加购' : h.user_action === 'purchase' ? '已购买' : h.user_action === 'fav' ? '心愿收藏' : '浏览足迹' }}
              </span>
              <span v-if="h.is_fav" class="px-1.5 py-0.5 rounded bg-[#FFF5EE] text-[#C7511F] text-[10px] border border-[#FAD8C4]">
                已收藏
              </span>
            </div>
            <div class="mt-1 flex items-center justify-between text-[11px] text-[#565959]">
              <PriceTag :price="h.price" />
              <span>{{ fmtTime(h.timestamp) }}</span>
            </div>
            <div class="mt-auto pt-2 flex items-center gap-2">
              <button
                type="button"
                @click="addToCart(h, 1)"
                class="amz-btn-yellow px-3 py-1 rounded-[7px] text-[11px] font-medium"
              >
                加入购物车
              </button>
              <button
                v-if="h.is_fav"
                type="button"
                @click="unfav(h)"
                class="text-[11px] text-[#007185] hover:text-[#C7511F] hover:underline"
              >
                取消收藏
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { api } from '../api/client'
import PriceTag from '../components/PriceTag.vue'
import StarRating from '../components/StarRating.vue'
import {
  addToCart,
  authUser,
  currentUser,
  currentUserId,
  fmtTime,
  isColdStartAccount,
  isMyAccount,
  loadRecommend,
  onImgError,
  prefModalOpen,
  primaryTitle,
  resetAccountInteractions,
  setUserCount,
  toast,
} from '../stores/appStore'

const activeTab = ref('all')
const tabs = [
  { key: 'all', label: '全部足迹' },
  { key: 'fav', label: '我的心愿单（收藏）' },
  { key: 'rate', label: '我的评分记录' },
]

const loading = ref(false)
const history = reactive({ total: 0, items: [] })

const filteredItems = computed(() => {
  if (activeTab.value === 'fav') return history.items.filter((h) => h.is_fav)
  if (activeTab.value === 'rate') return history.items.filter((h) => h.user_action === 'rate')
  return history.items
})

async function loadHistory() {
  loading.value = true
  try {
    const data = await api(`/api/users/${encodeURIComponent(currentUserId.value)}/history?limit=50`)
    history.total = data.total
    history.items = data.items
    if (typeof data.total === 'number') {
      setUserCount(data.total, currentUserId.value)
    }
  } catch (e) {
    toast('足迹加载失败：' + e.message, 'error')
  } finally {
    loading.value = false
  }
}

async function unfav(item) {
  try {
    const res = await api('/api/interactions', {
      method: 'POST',
      body: JSON.stringify({
        user_id: currentUserId.value,
        item_id: item.item_id,
        action_type: 'unfav',
      }),
    })
    item.is_fav = false
    setUserCount(res.interaction_count)
    loadRecommend()
    toast('已从心愿单移除')
  } catch (e) {
    toast('操作失败：' + e.message, 'error')
  }
}

async function onReset() {
  const ok = await resetAccountInteractions(currentUserId.value)
  if (ok) loadHistory()
}

watch(
  () => currentUserId.value,
  () => {
    loadHistory()
  },
  { immediate: true }
)
</script>
