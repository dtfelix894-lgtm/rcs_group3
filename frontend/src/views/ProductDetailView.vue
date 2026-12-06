<template>
  <div class="bg-white min-h-[75vh]">
    <div class="max-w-[1440px] mx-auto px-4 py-4">
      <!-- 面包屑导航 -->
      <nav class="text-xs text-[#565959] flex items-center flex-wrap gap-1.5 mb-4">
        <router-link to="/" class="hover:text-[#C7511F] hover:underline">智选美妆</router-link>
        <span>›</span>
        <router-link
          v-if="detail?.sub_category"
          :to="`/search?category=${encodeURIComponent(detail.sub_category)}`"
          class="hover:text-[#C7511F] hover:underline"
        >
          {{ detail.sub_category }}
        </router-link>
        <span v-if="detail?.sub_category">›</span>
        <span class="text-[#0F1111] truncate max-w-md">{{ detail ? primaryTitle(detail) : '加载中…' }}</span>
      </nav>

      <!-- 骨架屏 -->
      <div v-if="loading && !detail" class="grid lg:grid-cols-12 gap-6 py-6">
        <div class="lg:col-span-4 aspect-square rounded skeleton" />
        <div class="lg:col-span-5 space-y-4">
          <div class="h-8 rounded skeleton" />
          <div class="h-5 w-1/2 rounded skeleton" />
          <div class="h-44 rounded skeleton" />
        </div>
        <div class="lg:col-span-3 h-72 rounded skeleton" />
      </div>

      <!-- 加载失败重试 -->
      <div
        v-else-if="loadError && !detail"
        class="py-16 text-center border border-[#FAD8C4] rounded bg-[#FFF5EE]"
      >
        <div class="text-base font-bold text-[#C7511F]">商品详情加载失败</div>
        <p class="text-xs text-[#565959] mt-1">{{ loadError }}</p>
        <button
          type="button"
          @click="loadProduct(route.params.itemId)"
          class="amz-btn-yellow mt-4 px-5 py-1.5 rounded-[7px] text-xs font-medium"
        >
          重新加载
        </button>
      </div>

      <!-- 主体三栏 Amazon 商品详情 -->
      <div v-else-if="detail" class="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <!-- 左栏：主图展示 -->
        <div class="lg:col-span-4">
          <div
            @click="zoomOpen = true"
            class="border border-[#E7E7E7] bg-[#F7F7F7] rounded-[4px] aspect-square flex items-center justify-center p-6 cursor-zoom-in"
            title="点击查看大图"
          >
            <img
              :src="detail.image_url"
              @error="onImgError"
              :alt="detail.title"
              class="max-w-full max-h-full object-contain"
            />
          </div>
          <div class="text-center text-xs text-[#565959] mt-2">点击图片放大查看商品细节</div>
        </div>

        <!-- 中栏：核心商品信息 + 互动评分 + 评分分布直方图 -->
        <div class="lg:col-span-5 space-y-3">
          <div class="flex flex-wrap items-center gap-2 text-xs">
            <router-link
              v-if="detail.brand"
              :to="`/search?brand=${encodeURIComponent(detail.brand)}`"
              class="px-2 py-0.5 rounded bg-[#232F3E] text-white font-semibold hover:bg-[#37475A]"
            >
              品牌：{{ detail.brand }}
            </router-link>
            <router-link
              :to="`/search?category=${encodeURIComponent(detail.sub_category)}`"
              class="text-[#007185] hover:text-[#C7511F] hover:underline font-medium"
            >
              进入 {{ detail.sub_category }} 专馆
            </router-link>
            <span class="text-[#D5D9D9]">|</span>
            <span class="px-2 py-0.5 rounded bg-[#FEF8F2] text-[#C7511F] border border-[#F5DFC2] font-medium">
              Hot Score {{ Number(detail.hot_score).toFixed(4) }}
            </span>
          </div>

          <h1 class="text-xl md:text-2xl font-medium text-[#0F1111] leading-snug">
            {{ primaryTitle(detail) }}
          </h1>
          <p
            v-if="titleLang !== 'en' && detail.title_zh && detail.title_zh !== detail.title"
            class="text-xs text-[#565959] leading-snug"
          >
            英文原名：{{ detail.title }}
          </p>

          <!-- 功效标签 -->
          <div v-if="detail.tags?.length" class="flex flex-wrap gap-1.5">
            <router-link
              v-for="tag in detail.tags"
              :key="'dt-' + tag"
              :to="`/search?tag=${encodeURIComponent(tag)}`"
              class="px-2 py-0.5 rounded-full bg-[#E6F4F7] border border-[#CFE7F0] text-[#007185] hover:bg-[#D5EEF4] text-xs"
            >
              # {{ tag }}
            </router-link>
          </div>

          <!-- 推荐理由提示（若当前推荐池命中该商品） -->
          <div
            v-if="matchedRecReason"
            class="p-2.5 rounded-[4px] bg-[#F0F8FF] border border-[#CFE7F0] text-xs text-[#007185] space-y-1"
          >
            <div class="font-medium">{{ matchedRecReason.reason }}</div>
            <div v-if="matchedRecReason.reason_tags?.length" class="flex flex-wrap gap-1">
              <span
                v-for="rt in matchedRecReason.reason_tags"
                :key="'drt-' + rt"
                class="px-1.5 py-0.5 rounded bg-white border border-[#CFE7F0] text-[10px]"
              >
                {{ rt }}
              </span>
            </div>
          </div>

          <div class="flex items-center gap-3 pb-3 border-b border-[#E7E7E7]">
            <StarRating :rating="detail.avg_rating" :count="detail.rating_num" show-numeric />
            <span class="text-xs text-[#565959]">条真实顾客评价</span>
          </div>

          <div class="py-1">
            <div class="text-xs text-[#565959] mb-1">美妆参考价：</div>
            <PriceTag :price="detail.price" size="lg" />
          </div>

          <!-- 商品描述 -->
          <div class="pt-2 border-t border-[#E7E7E7]">
            <h3 class="text-sm font-bold text-[#0F1111] mb-1.5">关于此商品</h3>
            <p class="text-[13px] text-[#0F1111] leading-relaxed whitespace-pre-line">
              {{ detail.description || '该美妆商品暂无详细文字描述。' }}
            </p>
          </div>

          <!-- 真实 1–5 星评分分布直方图 + 月度活跃趋势 -->
          <div class="mt-4 p-4 rounded-[4px] border border-[#D5D9D9] bg-white space-y-4">
            <div class="flex items-center justify-between gap-2">
              <div>
                <h3 class="text-sm font-bold text-[#0F1111]">顾客星级分布与活跃趋势</h3>
                <p class="text-[11px] text-[#565959]">
                  <template v-if="ratingStats">
                    基于库内 {{ (ratingStats.total_ratings || 0).toLocaleString() }} 条真实交互评分 · 均分
                    {{ Number(ratingStats.avg_rating ?? detail.avg_rating ?? 0).toFixed(2) }}
                  </template>
                  <template v-else>正在聚合历史评分记录…</template>
                </p>
              </div>
              <button
                v-if="ratingStatsError"
                type="button"
                @click="loadRatingStats(detail.item_id)"
                class="text-xs text-[#007185] hover:underline"
              >
                ↻ 重试
              </button>
            </div>

            <div v-if="ratingStatsLoading && !ratingStats" class="space-y-2">
              <div v-for="n in 5" :key="'rs-sk-' + n" class="h-4 rounded skeleton" />
            </div>

            <div v-else-if="ratingStatsError && !ratingStats" class="text-xs text-[#C7511F]">
              评分统计加载失败：{{ ratingStatsError }}
            </div>

            <template v-else-if="ratingStats">
              <!-- 1-5 星百分比进度条 -->
              <div class="space-y-1.5">
                <div
                  v-for="row in histogramRows"
                  :key="'hg-' + row.star"
                  class="flex items-center gap-2.5 text-xs"
                >
                  <span class="w-10 text-[#007185] font-medium shrink-0">{{ row.star }} 星</span>
                  <div class="flex-1 h-3.5 bg-[#F0F2F2] rounded-[3px] overflow-hidden border border-[#E7E7E7]">
                    <div
                      class="h-full bg-[#FFA41C] transition-all duration-300"
                      :style="{ width: row.pct + '%' }"
                    />
                  </div>
                  <span class="w-12 text-right font-mono text-[#007185] shrink-0">{{ row.pct.toFixed(0) }}%</span>
                  <span class="w-14 text-right font-mono text-[11px] text-[#565959] shrink-0">
                    ({{ row.count }})
                  </span>
                </div>
              </div>

              <!-- 月度评分活跃趋势迷你图 -->
              <div v-if="trendPoints.length" class="pt-3 border-t border-[#E7E7E7]">
                <div class="flex items-center justify-between text-xs mb-2">
                  <span class="font-semibold text-[#0F1111]">月度评分活跃趋势</span>
                  <span class="text-[11px] text-[#565959]">
                    近 {{ trendPoints.length }} 个活跃月份
                  </span>
                </div>
                <div class="flex items-end gap-1 h-16 px-1">
                  <div
                    v-for="m in trendPoints"
                    :key="'mt-' + m.month"
                    class="flex-1 h-full flex items-end group relative"
                  >
                    <div
                      class="w-full rounded-t bg-[#007185]/75 group-hover:bg-[#FF9900] transition-colors"
                      :style="{ height: Math.max((m.count / maxTrendCount) * 100, 8) + '%' }"
                    />
                    <div class="pointer-events-none hidden group-hover:block absolute bottom-full left-1/2 -translate-x-1/2 mb-1 z-10 whitespace-nowrap rounded bg-[#131921] text-white text-[10px] px-1.5 py-0.5 shadow">
                      {{ m.month }}：{{ m.count }} 条（★{{ Number(m.avg || 0).toFixed(1) }}）
                    </div>
                  </div>
                </div>
                <div class="flex justify-between text-[10px] text-[#565959] mt-1">
                  <span>{{ trendPoints[0]?.month }}</span>
                  <span>{{ trendPoints[trendPoints.length - 1]?.month }}</span>
                </div>
              </div>
              <div v-else class="text-[11px] text-[#565959] pt-2 border-t border-[#E7E7E7]">
                暂无细分月度时间序列数据
              </div>
            </template>
          </div>

          <!-- 互动星级评价面板（实时触发个性化推荐更新） -->
          <div class="mt-4 p-4 rounded-[4px] border border-[#D5D9D9] bg-[#F7F7F7]">
            <div class="flex items-center justify-between gap-2 mb-2">
              <div class="text-sm font-bold text-[#0F1111]">为该美妆商品打分（实时优化推荐）</div>
              <span class="text-[11px] text-[#565959]">
                当前账号：{{ currentUser?.username || currentUserId }}
              </span>
            </div>
            <div class="flex flex-wrap items-center gap-3">
              <div class="flex items-center gap-1" @mouseleave="hoverStar = 0">
                <button
                  v-for="s in 5"
                  :key="'rate-' + s"
                  type="button"
                  @mouseenter="hoverStar = s"
                  @click="submitRate(s)"
                  :disabled="submitting"
                  class="text-2xl leading-none transition-transform hover:scale-110 disabled:opacity-50"
                  :class="(hoverStar || detail.user_rating || 0) >= s ? 'text-[#DE7921]' : 'text-[#D5D9D9]'"
                  :title="`评 ${s} 星`"
                >
                  ★
                </button>
              </div>
              <span class="text-xs font-medium" :class="detail.user_rating ? 'text-[#067D62]' : 'text-[#565959]'">
                {{ detail.user_rating ? `您已评 ${detail.user_rating} 星` : '点击星级即可打分，首页「猜你喜欢」立即更新' }}
              </span>
            </div>
          </div>
        </div>

        <!-- 右栏：经典 Amazon Buy Box -->
        <aside class="lg:col-span-3">
          <div class="border border-[#D5D9D9] rounded-[8px] p-4 space-y-3 bg-white">
            <PriceTag :price="detail.price" size="lg" />

            <div class="text-xs text-[#565959] leading-relaxed">
              <span class="text-[#007185] font-medium">智选极速达</span> 免运费配送至
              <button
                type="button"
                @click="locationModalOpen = true"
                class="text-[#007185] hover:text-[#C7511F] hover:underline font-medium"
              >
                {{ deliveryLocation.label }}
              </button>
              ，支持 7 天无理由退换
            </div>

            <div class="text-[17px] font-medium text-[#007600]">现货有售</div>

            <!-- 数量选择 -->
            <div class="flex items-center gap-2 text-xs">
              <label class="text-[#0F1111] font-medium">数量：</label>
              <select
                v-model.number="qty"
                class="px-2.5 py-1 rounded-[7px] border border-[#D5D9D9] bg-[#F0F2F2] text-xs outline-none cursor-pointer"
              >
                <option v-for="n in 10" :key="'q-' + n" :value="n">{{ n }}</option>
              </select>
            </div>

            <!-- 加入购物车 & 收藏 & 对比按钮 -->
            <button
              type="button"
              @click="addToCart(detail, qty)"
              class="amz-btn-yellow w-full py-2 rounded-full text-[13px] font-medium"
            >
              加入购物车
            </button>

            <button
              type="button"
              @click="toggleWishlist"
              :disabled="submitting"
              class="amz-btn-amber w-full py-2 rounded-full text-[13px] font-medium disabled:opacity-60"
            >
              {{ detail.user_is_fav ? '♥ 已在心愿单（点击取消）' : '♡ 加入心愿单（收藏）' }}
            </button>

            <button
              type="button"
              @click="toggleCompare(detail)"
              class="w-full py-1.5 rounded-full border text-xs font-medium transition"
              :class="
                isInCompare(detail.item_id)
                  ? 'border-[#067D62] bg-[#F0FDF4] text-[#067D62]'
                  : 'border-[#D5D9D9] bg-white hover:bg-[#F7F7F7] text-[#0F1111]'
              "
            >
              {{ isInCompare(detail.item_id) ? '✓ 已加入横向对比（点击取消）' : '⚖️ 加入横向对比' }}
            </button>

            <div class="pt-3 border-t border-[#E7E7E7] text-xs text-[#565959] space-y-1">
              <div class="flex justify-between">
                <span>配送与售后</span>
                <span class="text-[#0F1111]">智选美妆官方仓</span>
              </div>
              <div class="flex justify-between">
                <span>商品编号 (ASIN)</span>
                <span class="font-mono text-[#0F1111]">{{ detail.item_id }}</span>
              </div>
            </div>
          </div>
        </aside>
      </div>

      <!-- 下方：看了又看（Item-CF + TF-IDF 混合相似度） -->
      <div class="mt-8 pt-6 border-t border-[#D5D9D9]">
        <ProductCarousel
          title="浏览此商品的顾客也看了"
          subtitle="基于离线 Top-20 混合相似度与同类高分热门补充"
          :items="similar"
          :loading="similarLoading"
          show-add-cart
        />
      </div>

      <!-- 底部：最近浏览足迹横向联动商品带 -->
      <div v-if="otherRecent.length" class="mt-6 pt-6 border-t border-[#D5D9D9]">
        <ProductCarousel
          title="最近浏览足迹"
          subtitle="您近期查看过的其他美妆好物"
          :items="otherRecent"
          show-add-cart
        />
      </div>
    </div>

    <!-- 大图灯箱（Teleport 至 body 避免被底层 inert 容器锁定） -->
    <Teleport to="body">
      <transition name="fade">
        <div
          v-if="zoomOpen && detail"
          role="dialog"
          aria-modal="true"
          class="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4"
          @click="zoomOpen = false"
        >
          <div class="bg-white rounded p-4 max-w-2xl max-h-[88vh] relative" @click.stop>
            <button
              type="button"
              @click="zoomOpen = false"
              class="absolute top-2 right-2 w-8 h-8 rounded-full bg-[#F0F2F2] hover:bg-[#E3E6E6]"
            >
              ✕
            </button>
            <img
              :src="detail.image_url"
              @error="onImgError"
              class="max-h-[78vh] w-auto object-contain mx-auto"
            />
          </div>
        </div>
      </transition>
    </Teleport>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api, apiRatingStats } from '../api/client'
import PriceTag from '../components/PriceTag.vue'
import ProductCarousel from '../components/ProductCarousel.vue'
import StarRating from '../components/StarRating.vue'
import {
  addToCart,
  clearSession,
  currentUser,
  currentUserId,
  deliveryLocation,
  getPrefetchedProduct,
  isInCompare,
  loadRecommend,
  locationModalOpen,
  onImgError,
  popOverlay,
  primaryTitle,
  pushOverlay,
  rec,
  recentlyViewed,
  recordRecentlyViewed,
  setUserCount,
  titleLang,
  toast,
  toggleCompare,
  trackBehavior,
  trackBehaviorBeacon,
} from '../stores/appStore'

const route = useRoute()
const detail = ref(null)
const loading = ref(false)
const loadError = ref('')
const similar = ref([])
const similarLoading = ref(false)
const ratingStats = ref(null)
const ratingStatsLoading = ref(false)
const ratingStatsError = ref('')
const qty = ref(1)
const hoverStar = ref(0)
const submitting = ref(false)
const zoomOpen = ref(false)
let overlayHeld = false
let pvItemId = ''
let pvEnterAt = 0
let pvFlushed = false

function flushPvDwell() {
  if (!pvItemId || !pvEnterAt || pvFlushed) return
  const dwell = Math.max(0, Date.now() - pvEnterAt)
  pvFlushed = true
  if (dwell >= 200) {
    trackBehaviorBeacon(pvItemId, 'pv', { dwell_ms: dwell, meta: { source: 'detail_dwell' } })
  }
}

function onVisibilityChange() {
  if (document.visibilityState === 'hidden') {
    flushPvDwell()
  }
}

const matchedRecReason = computed(() => {
  if (!detail.value) return null
  return (rec.items || []).find((it) => it.item_id === detail.value.item_id) || null
})

const otherRecent = computed(() =>
  recentlyViewed.value.filter((it) => it.item_id !== detail.value?.item_id)
)

const histogramRows = computed(() => {
  const hist = ratingStats.value?.histogram || {}
  const total = Math.max(
    Number(ratingStats.value?.total_ratings) ||
      [5, 4, 3, 2, 1].reduce((s, st) => s + Number(hist[String(st)] || 0), 0),
    1
  )
  return [5, 4, 3, 2, 1].map((star) => {
    const count = Number(hist[String(star)] || 0)
    return {
      star,
      count,
      pct: (count / total) * 100,
    }
  })
})

const trendPoints = computed(() => {
  const list = ratingStats.value?.monthly_trend || []
  return list.slice(-18)
})

const maxTrendCount = computed(() =>
  Math.max(...trendPoints.value.map((m) => Number(m.count) || 0), 1)
)

watch(zoomOpen, (open) => {
  if (open && !overlayHeld) {
    pushOverlay()
    overlayHeld = true
  } else if (!open && overlayHeld) {
    popOverlay()
    overlayHeld = false
  }
})

function onEscZoom(e) {
  if (e.key === 'Escape' && zoomOpen.value) {
    zoomOpen.value = false
  }
}

onMounted(() => {
  window.addEventListener('keydown', onEscZoom)
  document.addEventListener('visibilitychange', onVisibilityChange)
})

onBeforeUnmount(() => {
  flushPvDwell()
  window.removeEventListener('keydown', onEscZoom)
  document.removeEventListener('visibilitychange', onVisibilityChange)
  if (overlayHeld) {
    popOverlay()
    overlayHeld = false
  }
})

async function loadRatingStats(itemId) {
  if (!itemId) return
  ratingStatsLoading.value = true
  ratingStatsError.value = ''
  try {
    ratingStats.value = await apiRatingStats(itemId)
  } catch (e) {
    ratingStatsError.value = e.message || '加载失败'
  } finally {
    ratingStatsLoading.value = false
  }
}

async function loadProduct(itemId) {
  if (!itemId) return
  if (pvItemId && pvItemId !== itemId) {
    flushPvDwell()
  }
  pvItemId = itemId
  pvEnterAt = Date.now()
  pvFlushed = false
  loadError.value = ''
  const cached = getPrefetchedProduct(itemId)
  if (cached) {
    detail.value = cached
    recordRecentlyViewed(cached)
  } else {
    detail.value = null
  }
  loading.value = !cached
  similarLoading.value = true
  ratingStats.value = null
  qty.value = 1
  const uid = encodeURIComponent(currentUserId.value)
  try {
    const [d, s] = await Promise.all([
      api(`/api/products/${encodeURIComponent(itemId)}?user_id=${uid}`),
      api(`/api/recommend/similar/${encodeURIComponent(itemId)}?limit=12`),
    ])
    detail.value = d
    recordRecentlyViewed(d)
    // 无感上报首屏 pv，确保用户切回首页即可触发实时意图推荐
    trackBehavior(itemId, 'pv', { dwell_ms: 0, meta: { source: 'detail_open', sub_category: d.sub_category || '' } })
    similar.value = (s.items || []).map((it) => ({
      ...it,
      reason:
        it.score != null
          ? `💡 相似匹配度 ${(it.score * 100).toFixed(1)}%`
          : '🔥 同类高分热门',
    }))
    loadRatingStats(itemId)
  } catch (e) {
    if (!detail.value) loadError.value = e.message || '网络异常'
    toast('商品加载失败：' + e.message, 'error')
  } finally {
    loading.value = false
    similarLoading.value = false
  }
}

async function submitInteraction(payload, okMsg) {
  if (!detail.value || submitting.value) return
  submitting.value = true
  try {
    const res = await api('/api/interactions', {
      method: 'POST',
      body: JSON.stringify({
        user_id: currentUserId.value,
        item_id: detail.value.item_id,
        ...payload,
      }),
    })
    detail.value.user_rating = res.user_rating
    detail.value.user_is_fav = res.user_is_fav
    detail.value.user_action = res.user_action
    setUserCount(res.interaction_count)
    toast(okMsg)
    loadRecommend()
    loadRatingStats(detail.value.item_id)
  } catch (e) {
    if (e.status === 401) {
      clearSession()
      toast('登录已过期，请重新登录', 'error')
    } else {
      toast('操作失败：' + e.message, 'error')
    }
  } finally {
    submitting.value = false
  }
}

function submitRate(star) {
  submitInteraction(
    { rating: star, action_type: 'rate' },
    `已评 ${star} 星！首页「猜你喜欢」推荐列表已为您实时更新`
  )
}

function toggleWishlist() {
  if (!detail.value) return
  if (detail.value.user_is_fav) {
    submitInteraction({ action_type: 'unfav' }, '已从心愿单移除，推荐列表已同步更新')
  } else {
    submitInteraction(
      { action_type: 'fav' },
      '已加入心愿单！首页「猜你喜欢」推荐列表已为您实时更新'
    )
  }
}

watch(
  [() => route.params.itemId, () => currentUserId.value],
  ([itemId]) => {
    loadProduct(itemId)
  },
  { immediate: true }
)
</script>
