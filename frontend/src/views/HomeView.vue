<template>
  <div class="pb-6">
    <!-- ===================== Hero 轮播横幅 ===================== -->
    <section class="relative max-w-[1500px] mx-auto overflow-hidden bg-[#131921]">
      <div
        class="relative h-[300px] sm:h-[360px] md:h-[440px] transition-colors duration-500"
        :style="{ background: activeSlide.bg }"
        @mouseenter="paused = true"
        @mouseleave="paused = false"
      >
        <div class="max-w-[1360px] mx-auto h-full px-8 sm:px-14 pt-6 md:pt-10 pb-24 md:pb-36 flex items-center justify-between gap-6">
          <!-- 左侧主文案 -->
          <div class="max-w-lg text-white z-10">
            <span class="inline-block px-2.5 py-0.5 rounded bg-white/15 backdrop-blur-sm text-[11px] font-semibold tracking-wide mb-2">
              {{ activeSlide.badge }}
            </span>
            <h1 class="text-2xl sm:text-3xl md:text-4xl font-bold leading-tight">
              {{ activeSlide.title }}
            </h1>
            <p class="mt-2 text-xs sm:text-sm text-white/90 leading-relaxed">
              {{ activeSlide.desc }}
            </p>
            <div class="mt-4 flex items-center gap-3">
              <router-link
                :to="activeSlide.to"
                class="amz-btn-yellow px-5 py-2 rounded-[7px] text-xs sm:text-sm font-semibold inline-block"
              >
                {{ activeSlide.cta }}
              </router-link>
              <router-link
                to="/search?sort=hot"
                class="text-xs sm:text-sm text-white underline hover:text-[#FEBD69]"
              >
                查看全站热销榜 ›
              </router-link>
            </div>
          </div>

          <!-- 右侧真实热门商品拼贴展示 -->
          <div class="hidden sm:grid grid-cols-2 gap-3 w-[260px] md:w-[340px] z-10 shrink-0">
            <router-link
              v-for="p in slideProducts"
              :key="p.item_id"
              :to="`/product/${p.item_id}`"
              class="bg-white/95 rounded-[4px] p-2 shadow-lg hover:scale-[1.03] transition-transform flex flex-col items-center"
            >
              <img
                :src="p.image_url"
                @error="onImgError"
                class="w-20 h-20 md:w-24 md:h-24 object-contain"
                :alt="p.title"
              />
              <span class="mt-1 text-[11px] text-[#0F1111] line-clamp-1 w-full text-center">
                {{ primaryTitle(p) }}
              </span>
            </router-link>
          </div>
        </div>

        <!-- 底部渐变融入手工画布 #E3E6E6 -->
        <div class="amz-hero-fade pointer-events-none absolute inset-x-0 bottom-0 h-28 md:h-40" />

        <!-- 左右切换按钮 -->
        <button
          type="button"
          @click="prevSlide"
          aria-label="上一张"
          class="absolute left-1 sm:left-2 top-1/3 -translate-y-1/2 w-10 h-16 flex items-center justify-center text-white/80 hover:text-white hover:bg-black/20 rounded"
        >
          <svg class="w-7 h-7" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7" />
          </svg>
        </button>
        <button
          type="button"
          @click="nextSlide"
          aria-label="下一张"
          class="absolute right-1 sm:right-2 top-1/3 -translate-y-1/2 w-10 h-16 flex items-center justify-center text-white/80 hover:text-white hover:bg-black/20 rounded"
        >
          <svg class="w-7 h-7" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7" />
          </svg>
        </button>
      </div>
    </section>

    <!-- ===================== 主体内容区（与 Hero 重叠） ===================== -->
    <div class="max-w-[1480px] mx-auto px-3 sm:px-5 space-y-5 -mt-14 sm:-mt-20 md:-mt-32 relative z-10">
      <!-- 橱窗异常重试提示 -->
      <div
        v-if="showcaseError && !showcase.quad_cards.length"
        class="bg-white border border-[#FAD8C4] p-4 flex items-center justify-between text-xs text-[#C7511F]"
      >
        <span>美妆橱窗加载失败：{{ showcaseError }}</span>
        <button
          type="button"
          @click="loadShowcase(true)"
          class="amz-btn-yellow px-3 py-1 rounded-[7px] font-medium"
        >
          重试加载
        </button>
      </div>

      <!-- 第一排：4 列经典 Amazon Quad-Cards + 智能个人卡 -->
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div
          v-for="card in primaryQuadCards"
          :key="'qc-' + card.category"
          class="bg-white p-5 border border-[#E7E7E7] flex flex-col justify-between"
        >
          <div>
            <h3 class="text-[19px] font-bold text-[#0F1111] mb-3">
              {{ quadHeadline(card.category) }}
            </h3>
            <div class="grid grid-cols-2 gap-3">
              <router-link
                v-for="item in card.items.slice(0, 4)"
                :key="'qi-' + item.item_id"
                :to="`/product/${item.item_id}`"
                class="group block"
              >
                <div class="bg-[#F7F7F7] aspect-square flex items-center justify-center p-2 overflow-hidden">
                  <img
                    :src="item.image_url"
                    @error="onImgError"
                    loading="lazy"
                    :alt="item.title"
                    class="max-w-full max-h-full object-contain group-hover:scale-105 transition-transform"
                  />
                </div>
                <div class="text-[12px] text-[#0F1111] group-hover:text-[#C7511F] line-clamp-1 mt-1">
                  {{ primaryTitle(item) }}
                </div>
              </router-link>
            </div>
          </div>
          <router-link
            :to="`/search?category=${encodeURIComponent(card.category)}`"
            class="mt-4 inline-block text-[13px] text-[#007185] hover:text-[#C7511F] hover:underline"
          >
            逛逛{{ card.category }}专馆
          </router-link>
        </div>

        <!-- 第 4 张卡片：智能登录引导 / 个人推荐概览卡 -->
        <div class="flex flex-col gap-4">
          <div class="bg-white p-5 border border-[#E7E7E7]">
            <template v-if="!authUser">
              <h3 class="text-[19px] font-bold text-[#0F1111] leading-snug">
                登录获得专属美妆推荐
              </h3>
              <p class="text-xs text-[#565959] mt-1.5">
                注册选择您的护肤、彩妆偏好，实时生成千人千面美妆清单
              </p>
              <router-link
                to="/auth/login"
                class="amz-btn-yellow block w-full py-1.5 rounded-[7px] text-center text-[13px] font-medium mt-3"
              >
                安全登录
              </router-link>
              <div class="text-center mt-2 text-xs text-[#565959]">
                还没有账号？
                <router-link to="/auth/register" class="text-[#007185] hover:text-[#C7511F] hover:underline">
                  立即注册
                </router-link>
              </div>
            </template>

            <template v-else>
              <div class="flex items-center justify-between gap-2">
                <h3 class="text-[18px] font-bold text-[#0F1111] truncate">
                  您好，{{ authUser.username }}
                </h3>
                <span class="px-2 py-0.5 rounded bg-[#E6F4F7] text-[#007185] text-[11px] font-semibold shrink-0">
                  {{ rec.is_cold_start ? '冷启动精选' : '个性化引擎' }}
                </span>
              </div>
              <p class="text-xs text-[#565959] mt-1.5">
                <template v-if="rec.is_cold_start && rec.cold_start_strategy === 'preference_hot'">
                  已根据您的兴趣偏好（{{ (rec.preferred_categories || []).join('、') }}）为您精选美妆好物
                </template>
                <template v-else-if="rec.is_cold_start">
                  给任意商品打 4~5 星或加入心愿单，即刻开启千人千面推荐
                </template>
                <template v-else>
                  已结合您最近 {{ rec.based_on_count }} 条高分偏好实时计算专属榜单
                </template>
              </p>
              <div class="mt-3 flex flex-wrap gap-1.5">
                <span
                  v-for="c in authUser.preferred_categories || []"
                  :key="'hc-' + c"
                  class="px-2 py-0.5 rounded-full bg-[#F7F7F7] border border-[#D5D9D9] text-[11px]"
                >
                  {{ CATEGORY_EMOJI[c] }} {{ c }}
                </span>
              </div>
              <div class="mt-3 flex items-center flex-wrap gap-3 text-xs">
                <button
                  type="button"
                  @click="prefModalOpen = true"
                  class="text-[#007185] hover:text-[#C7511F] hover:underline font-medium"
                >
                  调整美妆偏好
                </button>
                <router-link to="/orders" class="text-[#007185] hover:text-[#C7511F] hover:underline">
                  我的订单
                </router-link>
                <router-link to="/account" class="text-[#007185] hover:text-[#C7511F] hover:underline">
                  个人中心
                </router-link>
              </div>
            </template>
          </div>

          <!-- 下半张热门精选卡 -->
          <div v-if="hotItems[0]" class="bg-white p-4 border border-[#E7E7E7] flex-1 flex flex-col justify-between">
            <div class="flex items-center justify-between mb-2">
              <span class="text-xs font-bold text-[#C7511F]">今日美妆口碑焦点</span>
              <span class="amz-ribbon">Top 1</span>
            </div>
            <router-link :to="`/product/${hotItems[0].item_id}`" class="flex items-center gap-3 group">
              <img
                :src="hotItems[0].image_url"
                @error="onImgError"
                class="w-20 h-20 object-contain bg-[#F7F7F7] p-1.5 shrink-0"
              />
              <div class="min-w-0">
                <div class="text-xs text-[#0F1111] group-hover:text-[#C7511F] line-clamp-2 leading-snug">
                  {{ primaryTitle(hotItems[0]) }}
                </div>
                <div class="mt-1">
                  <StarRating :rating="hotItems[0].avg_rating" :count="hotItems[0].rating_num" />
                </div>
                <div class="mt-1">
                  <PriceTag :price="hotItems[0].price" />
                </div>
              </div>
            </router-link>
          </div>
        </div>
      </div>

      <!-- ===================== 猜你喜欢 横向货架 ===================== -->
      <div v-if="recError && !rec.items.length" class="bg-white p-5 border border-[#FAD8C4] flex items-center justify-between text-xs text-[#C7511F]">
        <span>个性化推荐加载失败：{{ recError }}</span>
        <button type="button" @click="loadRecommend" class="amz-btn-yellow px-3 py-1 rounded-[7px] font-medium">
          重试推荐
        </button>
      </div>
      <ProductCarousel
        v-else
        title="猜你喜欢 · 为您专属定制"
        :subtitle="recSubtitle"
        :items="rec.items"
        :loading="recLoading"
        show-reason
        show-dismiss
        show-add-cart
        more-to="/search?sort=hot"
        more-label="探索全部美妆"
        @dismiss="dismissRecommendedItem"
      >
        <template #header-actions>
          <button
            v-if="authUser && rec.is_cold_start"
            type="button"
            @click="prefModalOpen = true"
            class="text-xs px-2.5 py-1 rounded-[4px] border border-[#D5D9D9] bg-[#F7F7F7] hover:bg-[#EAEDED] text-[#0F1111]"
          >
            🎯 调整兴趣偏好
          </button>
          <button
            type="button"
            @click="openLab('behavior')"
            class="text-xs px-2.5 py-1 rounded-[4px] border border-[#D5D9D9] bg-[#F7F7F7] hover:bg-[#EAEDED] text-[#0F1111]"
            title="查看实时多行为漏斗与权重调优面板"
          >
            🎛️ 意图权重
          </button>
          <button
            type="button"
            @click="loadRecommend()"
            :disabled="recLoading"
            class="text-xs px-2.5 py-1 rounded-[4px] border border-[#D5D9D9] bg-white hover:bg-[#F7F7F7] text-[#007185] disabled:opacity-50"
          >
            ↻ 刷新推荐
          </button>
        </template>

        <template #banner>
          <div
            v-if="recIntentBanner"
            class="mb-3 px-3 py-2 rounded-[4px] border text-xs flex flex-wrap items-center justify-between gap-2"
            :class="
              rec.pipeline_info?.session_boost_active
                ? 'bg-[#EEF8FA] border-[#BEE3EC] text-[#005A6E]'
                : 'bg-[#F7FAFA] border-[#E3ECEE] text-[#3B4B52]'
            "
          >
            <div class="flex flex-wrap items-center gap-2">
              <span class="font-semibold">{{ recIntentBanner }}</span>
              <span
                v-if="useCustomWeights"
                class="px-1.5 py-0.5 rounded bg-[#FFD814] text-[#0F1111] text-[10px] font-semibold"
              >
                自定义权重生效中
              </span>
            </div>
            <span class="text-[11px] opacity-80">点击卡片右下角「✕ 不感兴趣」可即时避雷降权</span>
          </div>
        </template>
      </ProductCarousel>

      <!-- ===================== 美妆热销风云榜 ===================== -->
      <div v-if="hotError && !hotItems.length" class="bg-white p-5 border border-[#FAD8C4] flex items-center justify-between text-xs text-[#C7511F]">
        <span>热销榜加载失败：{{ hotError }}</span>
        <button type="button" @click="loadHot(12)" class="amz-btn-yellow px-3 py-1 rounded-[7px] font-medium">
          重试加载
        </button>
      </div>
      <ProductCarousel
        v-else
        title="美妆热销风云榜 · Best Sellers in Beauty"
        subtitle="基于贝叶斯加权评分与真实评价热度实时排序"
        :items="hotItems"
        :loading="hotLoading"
        top-badges
        show-add-cart
        more-to="/search?sort=hot"
        more-label="查看完整热销榜"
      />

      <!-- ===================== 第二排：4 列美妆细分专馆 ===================== -->
      <div v-if="showcase.dept_cards.length" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div
          v-for="card in showcase.dept_cards"
          :key="'dc-' + card.category"
          class="bg-white p-5 border border-[#E7E7E7] flex flex-col justify-between"
        >
          <div>
            <h3 class="text-[18px] font-bold text-[#0F1111] mb-3">
              {{ CATEGORY_EMOJI[card.category] }} {{ card.category }}专馆
            </h3>
            <div class="grid grid-cols-2 gap-3">
              <router-link
                v-for="item in card.items.slice(0, 4)"
                :key="'di-' + item.item_id"
                :to="`/product/${item.item_id}`"
                class="group block"
              >
                <div class="bg-[#F7F7F7] aspect-square flex items-center justify-center p-2 overflow-hidden">
                  <img
                    :src="item.image_url"
                    @error="onImgError"
                    loading="lazy"
                    :alt="item.title"
                    class="max-w-full max-h-full object-contain group-hover:scale-105 transition-transform"
                  />
                </div>
                <div class="text-[12px] text-[#0F1111] group-hover:text-[#C7511F] line-clamp-1 mt-1">
                  {{ primaryTitle(item) }}
                </div>
              </router-link>
            </div>
          </div>
          <router-link
            :to="`/search?category=${encodeURIComponent(card.category)}`"
            class="mt-4 inline-block text-[13px] text-[#007185] hover:text-[#C7511F] hover:underline"
          >
            探索{{ card.category }}
          </router-link>
        </div>
      </div>

      <!-- ===================== 护肤 & 彩妆专题货架 ===================== -->
      <ProductCarousel
        v-for="shelf in showcase.shelves"
        :key="'sh-' + shelf.category"
        :title="shelf.title"
        :subtitle="`精选 ${shelf.category} 高分口碑好物`"
        :items="shelf.items"
        :loading="showcaseLoading"
        show-add-cart
        :more-to="`/search?category=${encodeURIComponent(shelf.category)}`"
        :more-label="`浏览全部${shelf.category}`"
      />

      <!-- ===================== 最近浏览足迹（横向联动商品带） ===================== -->
      <ProductCarousel
        v-if="recentlyViewed.length"
        title="最近浏览足迹"
        subtitle="记录您近期看过的美妆单品，支持快速对比与一键加购"
        :items="recentlyViewed"
        show-add-cart
      >
        <template #header-actions>
          <button
            type="button"
            @click="clearRecentlyViewed"
            class="text-xs text-[#565959] hover:text-[#C7511F] hover:underline"
          >
            清空足迹
          </button>
        </template>
      </ProductCarousel>

      <!-- ===================== 底部 Amazon 登录引导条 ===================== -->
      <section v-if="!authUser" class="bg-white border border-[#E7E7E7] py-7 px-4 text-center">
        <div class="max-w-xs mx-auto">
          <div class="text-[13px] text-[#0F1111] mb-2">查看属于您的个性化美妆推荐</div>
          <router-link
            to="/auth/login"
            class="amz-btn-yellow block w-full py-1.5 rounded-[7px] text-[13px] font-semibold"
          >
            立即登录
          </router-link>
          <div class="text-[11px] text-[#565959] mt-2">
            新顾客？
            <router-link to="/auth/register" class="text-[#007185] hover:text-[#C7511F] hover:underline">
              点此免费注册
            </router-link>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, onActivated, onBeforeUnmount, onMounted, ref } from 'vue'
import PriceTag from '../components/PriceTag.vue'
import ProductCarousel from '../components/ProductCarousel.vue'
import StarRating from '../components/StarRating.vue'
import {
  authUser,
  CATEGORY_EMOJI,
  clearRecentlyViewed,
  dismissRecommendedItem,
  hasBlockingModal,
  hotError,
  hotItems,
  hotLoading,
  loadHot,
  loadRecommend,
  loadShowcase,
  onImgError,
  openLab,
  prefModalOpen,
  primaryTitle,
  rec,
  recDirty,
  recError,
  recLoading,
  recentlyViewed,
  showcase,
  showcaseError,
  showcaseLoading,
  useCustomWeights,
} from '../stores/appStore'

defineOptions({ name: 'HomeView' })

const slides = [
  {
    badge: '智选美妆 · 106,293 件甄选商品',
    title: '发现更懂你的护肤与彩妆日常',
    desc: '融合百万级真实美妆评分与语义特征，每一次点赞、收藏与评分都实时重塑您的专属美妆橱窗。',
    cta: '探索人气护肤',
    to: '/search?category=%E6%8A%A4%E8%82%A4',
    category: '护肤',
    bg: 'linear-gradient(120deg, #1F3A52 0%, #232F3E 55%, #37475A 100%)',
  },
  {
    badge: '热销口碑专场 · Best Sellers',
    title: '殿堂级美妆榜单，高分零踩雷',
    desc: '采用贝叶斯加权排序算法综合好评率与评价规模，一眼锁定全球消费者复购最多的美妆单品。',
    cta: '逛逛口碑彩妆',
    to: '/search?category=%E5%BD%A9%E5%A6%86',
    category: '彩妆',
    bg: 'linear-gradient(120deg, #4B2335 0%, #2D1F34 55%, #232F3E 100%)',
  },
  {
    badge: '沙龙香氛与美发护理',
    title: '从清晨沐浴到夜间修护的仪式感',
    desc: '涵盖香水香氛、美发护发、美甲工具与身体护理十大细分专馆，支持中英双语一键切换对照。',
    cta: '进入香氛专馆',
    to: '/search?category=%E9%A6%99%E6%B0%B4%E9%A6%99%E6%B0%9B',
    category: '香水香氛',
    bg: 'linear-gradient(120deg, #27443B 0%, #1F353A 55%, #232F3E 100%)',
  },
]

const slideIndex = ref(0)
const paused = ref(false)
let timer = null

const activeSlide = computed(() => slides[slideIndex.value])

const slideProducts = computed(() => {
  const cat = activeSlide.value.category
  const matched = showcase.quad_cards.find((c) => c.category === cat)
  if (matched?.items?.length) return matched.items.slice(0, 4)
  return hotItems.value.slice(0, 4)
})

const primaryQuadCards = computed(() => showcase.quad_cards.slice(0, 3))

function quadHeadline(cat) {
  const map = {
    '护肤': '护肤必买清单 · 保湿修护',
    '彩妆': '彩妆人气之选 · 质感底妆',
    '美发护发': '沙龙美发护发 · 顺滑光泽',
  }
  return map[cat] || `${cat}精选`
}

const recSubtitle = computed(() => {
  if (rec.is_cold_start && rec.cold_start_strategy === 'preference_hot') {
    return `偏好冷启动 · 已为您优先匹配「${(rec.preferred_categories || []).join('、')}」高分热卖`
  }
  if (rec.is_cold_start) {
    return '冷启动热销推荐 · 浏览商品详情、加入购物车或评分即可秒级开启千人千面'
  }
  return `双轨实时个性化 · 基于 ${rec.based_on_count} 条融合信号（多路召回 + 8维精排 + MMR 重排）`
})

const recIntentBanner = computed(() => {
  const pi = rec.pipeline_info
  if (!pi || rec.is_cold_start) return ''
  const parts = []
  if (pi.implicit_seed_count > 0) parts.push(`${pi.implicit_seed_count} 项隐式行为(浏览/加购/收藏/购买)`)
  if (pi.explicit_seed_count > 0) parts.push(`${pi.explicit_seed_count} 条显式评分`)
  if (pi.dislike_suppressed_count > 0) parts.push(`已避雷屏蔽 ${pi.dislike_suppressed_count} 项不感兴趣`)
  if (!parts.length) return ''
  const prefix = pi.session_boost_active ? '⚡ 实时会话意图已激活：' : '🧭 双轨融合画像：'
  return prefix + parts.join(' · ')
})

onActivated(() => {
  if (recDirty.value) {
    loadRecommend()
  }
})

function nextSlide() {
  slideIndex.value = (slideIndex.value + 1) % slides.length
}
function prevSlide() {
  slideIndex.value = (slideIndex.value - 1 + slides.length) % slides.length
}

onMounted(() => {
  timer = setInterval(() => {
    if (!paused.value && !hasBlockingModal.value) nextSlide()
  }, 6000)
})

onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})
</script>
