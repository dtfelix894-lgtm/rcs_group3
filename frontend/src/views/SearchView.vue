<template>
  <div class="bg-white min-h-[70vh]">
    <!-- 顶部结果统计、视图切换与排序栏 -->
    <div class="border-b border-[#D5D9D9] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.05)]">
      <div class="max-w-[1500px] mx-auto px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-[13px]">
        <div class="text-[#0F1111]">
          <span v-if="!loading">
            展示 <b class="text-[#0F1111]">{{ items.length.toLocaleString() }}</b>
            <template v-if="total !== null">
              / <b class="text-[#C7511F]">{{ total.toLocaleString() }}</b>
            </template>
            件美妆结果
          </span>
          <span v-else>正在检索美妆商品…</span>
        </div>

        <div class="flex items-center gap-2 flex-wrap">
          <!-- 移动端筛选开关 -->
          <button
            type="button"
            @click="mobileFilterOpen = !mobileFilterOpen"
            class="lg:hidden px-3 py-1 rounded border border-[#D5D9D9] bg-[#F0F2F2] text-xs font-medium"
          >
            筛选条件 {{ mobileFilterOpen ? '▲' : '▼' }}
          </button>

          <!-- 网格 / 列表双视图切换 -->
          <div class="inline-flex rounded-[7px] border border-[#D5D9D9] bg-[#F0F2F2] p-0.5 text-xs">
            <button
              type="button"
              @click="viewMode = 'grid'"
              aria-label="网格视图"
              class="px-2.5 py-1 rounded-[5px] font-medium transition"
              :class="viewMode === 'grid' ? 'bg-white text-[#0F1111] shadow-sm' : 'text-[#565959] hover:text-[#0F1111]'"
            >
              ⊞ 网格
            </button>
            <button
              type="button"
              @click="viewMode = 'list'"
              aria-label="列表视图"
              class="px-2.5 py-1 rounded-[5px] font-medium transition"
              :class="viewMode === 'list' ? 'bg-white text-[#0F1111] shadow-sm' : 'text-[#565959] hover:text-[#0F1111]'"
            >
              ☰ 列表
            </button>
          </div>

          <label class="text-xs text-[#565959]">排序方式：</label>
          <select
            :value="filters.sort"
            @change="updateFilter({ sort: $event.target.value })"
            class="px-2.5 py-1 rounded-[7px] border border-[#D5D9D9] bg-[#F0F2F2] hover:bg-[#E3E6E6] text-xs font-medium outline-none cursor-pointer"
          >
            <option value="default">综合相关</option>
            <option value="hot">热度最高 (Best Sellers)</option>
            <option value="rating">评分最高</option>
            <option value="reviews">评价最多</option>
            <option value="price_asc">价格：由低到高</option>
            <option value="price_desc">价格：由高到低</option>
          </select>
        </div>
      </div>

      <!-- Active Filter Chips 栏 -->
      <div
        v-if="activeChips.length"
        class="max-w-[1500px] mx-auto px-4 pb-2.5 flex items-center flex-wrap gap-1.5 text-xs"
      >
        <span class="text-[#565959]">已选条件：</span>
        <button
          v-for="chip in activeChips"
          :key="chip.key"
          type="button"
          @click="chip.clear()"
          class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-[#FEF8F2] border border-[#F5DFC2] text-[#C7511F] hover:bg-[#FCECD9]"
        >
          <span>{{ chip.label }}</span>
          <span class="font-bold">✕</span>
        </button>
        <button
          type="button"
          @click="clearAllFilters"
          class="ml-1 text-[#007185] hover:text-[#C7511F] hover:underline font-medium"
        >
          一键重置
        </button>
      </div>
    </div>

    <!-- 主体：左侧筛选栏 + 右侧商品区 -->
    <div class="max-w-[1500px] mx-auto px-4 py-4 flex flex-col lg:flex-row gap-6">
      <!-- 左侧 Amazon 筛选栏 -->
      <aside
        class="lg:w-[250px] shrink-0 space-y-5 text-[13px] border-b lg:border-b-0 lg:border-r border-[#E7E7E7] pb-4 lg:pb-0 lg:pr-4"
        :class="mobileFilterOpen ? 'block' : 'hidden lg:block'"
      >
        <!-- 仅看有报价开关 -->
        <div class="pb-3 border-b border-[#E7E7E7]">
          <label class="flex items-center justify-between cursor-pointer select-none">
            <span class="font-bold text-[#0F1111]">仅看有报价商品</span>
            <input
              type="checkbox"
              :checked="filters.has_price === '1'"
              @change="updateFilter({ has_price: $event.target.checked ? '1' : '' })"
              class="w-4 h-4 accent-[#007185] cursor-pointer"
            />
          </label>
        </div>

        <!-- 美妆品类 -->
        <div>
          <h3 class="font-bold text-[#0F1111] mb-2">美妆品类</h3>
          <ul class="space-y-1">
            <li>
              <button
                type="button"
                @click="updateFilter({ category: '' })"
                class="text-left hover:text-[#C7511F]"
                :class="!filters.category ? 'font-bold text-[#C7511F]' : 'text-[#0F1111]'"
              >
                全部分类
              </button>
            </li>
            <li v-for="c in catList" :key="'sf-' + c.name">
              <button
                type="button"
                @click="updateFilter({ category: c.name })"
                class="w-full flex items-center justify-between text-left hover:text-[#C7511F]"
                :class="filters.category === c.name ? 'font-bold text-[#C7511F]' : 'text-[#0F1111]'"
              >
                <span>{{ c.name }}</span>
                <span v-if="c.count" class="text-[11px] text-[#565959]">{{ c.count.toLocaleString() }}</span>
              </button>
            </li>
          </ul>
        </div>

        <!-- 品牌筛选 -->
        <div v-if="facets.brands.length" class="pt-3 border-t border-[#E7E7E7]">
          <div class="flex items-center justify-between mb-2">
            <h3 class="font-bold text-[#0F1111]">热门品牌</h3>
            <button
              v-if="filters.brand"
              type="button"
              @click="updateFilter({ brand: '' })"
              class="text-[11px] text-[#007185] hover:underline"
            >
              不限
            </button>
          </div>
          <ul class="space-y-1 max-h-48 overflow-y-auto pr-1">
            <li v-for="b in visibleBrands" :key="'br-' + b.name">
              <button
                type="button"
                @click="updateFilter({ brand: filters.brand === b.name ? '' : b.name })"
                class="w-full flex items-center justify-between text-left hover:text-[#C7511F]"
                :class="filters.brand === b.name ? 'font-bold text-[#C7511F]' : 'text-[#0F1111]'"
              >
                <span class="truncate pr-2">{{ b.name }}</span>
                <span class="text-[11px] text-[#565959] shrink-0">{{ b.count.toLocaleString() }}</span>
              </button>
            </li>
          </ul>
          <button
            v-if="facets.brands.length > 10"
            type="button"
            @click="showAllBrands = !showAllBrands"
            class="mt-1.5 text-[11px] text-[#007185] hover:text-[#C7511F] hover:underline"
          >
            {{ showAllBrands ? '收起品牌 ▲' : `展开全部 ${facets.brands.length} 个品牌 ▼` }}
          </button>
        </div>

        <!-- 功效标签筛选 -->
        <div v-if="facets.tags.length" class="pt-3 border-t border-[#E7E7E7]">
          <div class="flex items-center justify-between mb-2">
            <h3 class="font-bold text-[#0F1111]">功效标签</h3>
            <button
              v-if="filters.tag"
              type="button"
              @click="updateFilter({ tag: '' })"
              class="text-[11px] text-[#007185] hover:underline"
            >
              不限
            </button>
          </div>
          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="t in facets.tags"
              :key="'tg-' + t.name"
              type="button"
              @click="updateFilter({ tag: filters.tag === t.name ? '' : t.name })"
              class="px-2 py-0.5 rounded-full text-[11px] border transition"
              :class="
                filters.tag === t.name
                  ? 'bg-[#232F3E] text-white border-[#232F3E]'
                  : 'bg-[#F7F7F7] text-[#0F1111] border-[#D5D9D9] hover:border-[#FF9900]'
              "
            >
              {{ t.name }}
            </button>
          </div>
        </div>

        <!-- 顾客评分 -->
        <div class="pt-3 border-t border-[#E7E7E7]">
          <h3 class="font-bold text-[#0F1111] mb-2">顾客评分</h3>
          <ul class="space-y-1.5">
            <li v-for="r in [4, 3, 2]" :key="'sr-' + r">
              <button
                type="button"
                @click="updateFilter({ min_rating: filters.min_rating === String(r) ? '' : String(r) })"
                class="flex items-center gap-1.5 hover:text-[#C7511F]"
                :class="filters.min_rating === String(r) ? 'font-bold text-[#C7511F]' : 'text-[#0F1111]'"
              >
                <StarRating :rating="r" />
                <span>及以上</span>
              </button>
            </li>
          </ul>
        </div>

        <!-- 价格区间 -->
        <div class="pt-3 border-t border-[#E7E7E7]">
          <h3 class="font-bold text-[#0F1111] mb-2">价格区间</h3>
          <ul class="space-y-1">
            <li v-for="pr in pricePresets" :key="pr.label">
              <button
                type="button"
                @click="applyPricePreset(pr)"
                class="text-left hover:text-[#C7511F]"
                :class="isPricePresetActive(pr) ? 'font-bold text-[#C7511F]' : 'text-[#0F1111]'"
              >
                {{ pr.label }}
              </button>
            </li>
          </ul>

          <form @submit.prevent="applyCustomPrice" class="mt-2.5 space-y-1.5">
            <div class="flex items-center gap-1.5">
              <input
                v-model="customMin"
                @input="priceTouched = true"
                @blur="priceTouched = true"
                type="number"
                min="0"
                step="1"
                placeholder="$ 低"
                class="w-16 px-2 py-1 rounded border text-xs outline-none transition"
                :class="customPriceError ? 'border-[#C40000] ring-1 ring-[#C40000]/20' : 'border-[#888C8C] focus:border-[#007185]'"
              />
              <span class="text-[#565959]">-</span>
              <input
                v-model="customMax"
                @input="priceTouched = true"
                @blur="priceTouched = true"
                type="number"
                min="0"
                step="1"
                placeholder="$ 高"
                class="w-16 px-2 py-1 rounded border text-xs outline-none transition"
                :class="customPriceError ? 'border-[#C40000] ring-1 ring-[#C40000]/20' : 'border-[#888C8C] focus:border-[#007185]'"
              />
              <button
                type="submit"
                :disabled="Boolean(customPriceError)"
                class="px-2.5 py-1 rounded-[7px] border border-[#D5D9D9] bg-white hover:bg-[#F7F7F7] text-xs font-medium disabled:opacity-45 disabled:cursor-not-allowed"
              >
                确定
              </button>
            </div>
            <div v-if="customPriceError" role="alert" class="text-[11px] text-[#C40000] leading-snug">
              {{ customPriceError }}
            </div>
          </form>
        </div>
      </aside>

      <!-- 右侧商品结果区 -->
      <section class="flex-1 min-w-0">
        <!-- 同义词扩展提示条 -->
        <div
          v-if="synonymsUsed.length"
          class="mb-3.5 px-3.5 py-2 rounded-[4px] bg-[#F0F8FF] border border-[#CFE7F0] text-xs text-[#007185] flex items-center justify-between gap-2 flex-wrap"
        >
          <div>
            🔍 已为您自动扩展美妆中英文同义词：
            <span class="font-mono font-semibold text-[#0F1111]">{{ synonymsUsed.join(', ') }}</span>
          </div>
          <span class="text-[11px] text-[#565959]">pg_trgm 加速检索</span>
        </div>

        <!-- 初始加载骨架屏 -->
        <div v-if="loading && !items.length" class="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-4">
          <div v-for="n in 12" :key="'sk-' + n" class="h-[340px] rounded skeleton" />
        </div>

        <!-- 初始请求网络异常重试 -->
        <div
          v-else-if="initialError && !items.length"
          class="py-16 text-center border border-[#FAD8C4] rounded bg-[#FFF5EE]"
        >
          <div class="text-base font-bold text-[#C7511F]">商品检索失败</div>
          <p class="text-xs text-[#565959] mt-1">{{ initialError }}</p>
          <button
            type="button"
            @click="fetchResults(false)"
            class="amz-btn-yellow mt-4 px-5 py-1.5 rounded-[7px] text-xs font-medium"
          >
            重新加载
          </button>
        </div>

        <!-- 空结果 -->
        <div
          v-else-if="!items.length"
          class="py-16 text-center border border-[#E7E7E7] rounded bg-[#F7F7F7]"
        >
          <div class="text-base font-bold text-[#0F1111]">未找到符合当前筛选条件的美妆商品</div>
          <p class="text-xs text-[#565959] mt-1">试试放宽价格区间或切换其他美妆分类、品牌、功效标签</p>
          <button
            type="button"
            @click="clearAllFilters"
            class="amz-btn-yellow mt-4 px-5 py-1.5 rounded-[7px] text-xs font-medium"
          >
            查看全部热门美妆
          </button>
        </div>

        <!-- 商品列表（网格 / 列表双视图） -->
        <div
          v-else
          :class="
            viewMode === 'list'
              ? 'space-y-3'
              : 'grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-3.5'
          "
        >
          <ProductCard
            v-for="item in items"
            :key="'sr-' + item.item_id"
            :item="item"
            :view-mode="viewMode"
            show-add-cart
            show-hot-score
          />
        </div>

        <!-- 底部游标分页懒加载哨兵区 -->
        <div v-if="items.length" ref="sentinelRef" class="mt-6 py-4">
          <template v-if="loadingMore">
            <div class="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-3.5 mb-4">
              <div v-for="n in 4" :key="'sk-more-' + n" class="h-[340px] rounded skeleton" />
            </div>
            <div class="flex items-center justify-center gap-2 text-xs text-[#565959]">
              <span class="inline-block w-3.5 h-3.5 border-2 border-[#FF9900] border-t-transparent rounded-full animate-spin" />
              <span>正在极速游标加载第 {{ currentPage + 1 }} 页（已加载 {{ items.length.toLocaleString() }} 件）…</span>
            </div>
          </template>

          <div
            v-else-if="loadError"
            class="text-center py-3 px-4 rounded-[4px] border border-[#F5DFC2] bg-[#FEF8F2] text-xs text-[#C7511F]"
          >
            <span>第 {{ currentPage + 1 }} 页加载失败：{{ loadError }}</span>
            <button
              type="button"
              @click="retryLoadMore"
              class="ml-2 text-[#007185] hover:text-[#C7511F] underline font-medium"
            >
              重试加载下一页
            </button>
          </div>

          <div v-else-if="hasMore" class="text-center text-xs text-[#565959]">
            第 {{ currentPage }} 页 · 已加载 {{ items.length.toLocaleString() }}
            <template v-if="total !== null"> / {{ total.toLocaleString() }}</template>
            件 · 向下滚动自动加载更多
          </div>

          <div v-else class="text-center text-xs text-[#565959] pt-2 border-t border-[#E7E7E7]">
            已展示全部 {{ items.length.toLocaleString() }} 件美妆商品（共 {{ currentPage }} 页）
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onActivated, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiSearchProducts } from '../api/client'
import ProductCard from '../components/ProductCard.vue'
import StarRating from '../components/StarRating.vue'
import {
  categories,
  facets,
  hasBlockingModal,
  INTEREST_CATEGORIES,
  loadFacets,
  toast,
} from '../stores/appStore'

defineOptions({ name: 'SearchView' })

const PAGE_SIZE = 24
const SORT_LABELS = {
  hot: '热度最高',
  rating: '评分最高',
  reviews: '评价最多',
  price_asc: '价格从低到高',
  price_desc: '价格从高到低',
}

const route = useRoute()
const router = useRouter()

const items = ref([])
const total = ref(0)
const nextCursor = ref('')
const synonymsUsed = ref([])
const loading = ref(false)
const loadingMore = ref(false)
const initialError = ref('')
const loadError = ref('')
const currentPage = ref(0)
const hasMore = ref(false)
const sentinelRef = ref(null)
const mobileFilterOpen = ref(false)
const viewMode = ref('grid')
const showAllBrands = ref(false)
const customMin = ref('')
const customMax = ref('')
const priceTouched = ref(false)

const customPriceError = computed(() => {
  const minStr = String(customMin.value ?? '').trim()
  const maxStr = String(customMax.value ?? '').trim()
  if (!minStr && !maxStr) return ''
  const minVal = minStr ? Number(minStr) : null
  const maxVal = maxStr ? Number(maxStr) : null
  if (minVal !== null && (Number.isNaN(minVal) || minVal < 0)) return '最低价须为非负数字'
  if (maxVal !== null && (Number.isNaN(maxVal) || maxVal < 0)) return '最高价须为非负数字'
  if (minVal !== null && maxVal !== null && minVal > maxVal) return '最低价不能高于最高价'
  return ''
})

let fetchSeq = 0
let observer = null
let lastRouteKey = ''

const filters = reactive({
  q: '',
  category: '',
  brand: '',
  tag: '',
  has_price: '',
  sort: 'default',
  min_rating: '',
  min_price: '',
  max_price: '',
})

const pricePresets = [
  { label: '$10 以下', min: '', max: '10' },
  { label: '$10 - $25', min: '10', max: '25' },
  { label: '$25 - $50', min: '25', max: '50' },
  { label: '$50 以上', min: '50', max: '' },
]

const catList = computed(() =>
  categories.value.length
    ? categories.value
    : INTEREST_CATEGORIES.map((name) => ({ name, count: 0 }))
)

const visibleBrands = computed(() =>
  showAllBrands.value ? facets.brands : facets.brands.slice(0, 10)
)

const activeChips = computed(() => {
  const chips = []
  if (filters.q) {
    chips.push({ key: 'q', label: `关键词：${filters.q}`, clear: () => updateFilter({ q: '' }) })
  }
  if (filters.category) {
    chips.push({ key: 'cat', label: `品类：${filters.category}`, clear: () => updateFilter({ category: '' }) })
  }
  if (filters.brand) {
    chips.push({ key: 'brand', label: `品牌：${filters.brand}`, clear: () => updateFilter({ brand: '' }) })
  }
  if (filters.tag) {
    chips.push({ key: 'tag', label: `功效：${filters.tag}`, clear: () => updateFilter({ tag: '' }) })
  }
  if (filters.has_price === '1') {
    chips.push({ key: 'has_price', label: '仅看有报价', clear: () => updateFilter({ has_price: '' }) })
  }
  if (filters.min_rating) {
    chips.push({ key: 'rating', label: `${filters.min_rating} 星及以上`, clear: () => updateFilter({ min_rating: '' }) })
  }
  if (filters.min_price || filters.max_price) {
    const label =
      filters.min_price && filters.max_price
        ? `$${filters.min_price} - $${filters.max_price}`
        : filters.min_price
        ? `$${filters.min_price} 以上`
        : `$${filters.max_price} 以下`
    chips.push({
      key: 'price',
      label: `价格：${label}`,
      clear: () => updateFilter({ min_price: '', max_price: '' }),
    })
  }
  if (filters.sort && filters.sort !== 'default') {
    chips.push({
      key: 'sort',
      label: `排序：${SORT_LABELS[filters.sort] || filters.sort}`,
      clear: () => updateFilter({ sort: 'default' }),
    })
  }
  return chips
})

function syncFromRoute() {
  const q = route.query
  filters.q = typeof q.q === 'string' ? q.q : ''
  filters.category = typeof q.category === 'string' ? q.category : ''
  filters.brand = typeof q.brand === 'string' ? q.brand : ''
  filters.tag = typeof q.tag === 'string' ? q.tag : ''
  filters.has_price = q.has_price === '1' || q.has_price === 'true' ? '1' : ''
  filters.sort = typeof q.sort === 'string' ? q.sort : 'default'
  filters.min_rating = typeof q.min_rating === 'string' ? q.min_rating : ''
  filters.min_price = typeof q.min_price === 'string' ? q.min_price : ''
  filters.max_price = typeof q.max_price === 'string' ? q.max_price : ''
  customMin.value = filters.min_price
  customMax.value = filters.max_price
}

function maybeLoadIfSentinelVisible() {
  if (
    route.name !== 'search' ||
    hasBlockingModal.value ||
    !hasMore.value ||
    !sentinelRef.value ||
    loading.value ||
    loadingMore.value ||
    loadError.value
  ) {
    return
  }
  const rect = sentinelRef.value.getBoundingClientRect()
  if (rect.top <= window.innerHeight + 260) {
    fetchResults(true)
  }
}

async function fetchResults(append = false) {
  if (append) {
    if (
      hasBlockingModal.value ||
      loading.value ||
      loadingMore.value ||
      !hasMore.value ||
      loadError.value
    ) {
      return
    }
    loadingMore.value = true
  } else {
    loading.value = true
    loadingMore.value = false
    initialError.value = ''
    items.value = []
    nextCursor.value = ''
    synonymsUsed.value = []
    currentPage.value = 0
    hasMore.value = false
    total.value = 0
  }
  loadError.value = ''
  const seq = ++fetchSeq

  try {
    const queryObj = {
      q: filters.q,
      category: filters.category,
      brand: filters.brand,
      tag: filters.tag,
      sort: filters.sort || 'default',
      limit: PAGE_SIZE,
    }
    if (filters.has_price === '1') queryObj.has_price = '1'
    if (filters.min_rating) queryObj.min_rating = filters.min_rating
    if (filters.min_price) queryObj.min_price = filters.min_price
    if (filters.max_price) queryObj.max_price = filters.max_price

    if (append) {
      queryObj.skip_count = '1'
      if (nextCursor.value) {
        queryObj.cursor = nextCursor.value
      } else {
        queryObj.offset = items.value.length
      }
    } else {
      queryObj.offset = 0
    }

    const data = await apiSearchProducts(queryObj)
    if (seq !== fetchSeq) return

    const batch = data.items || []
    if (!append) {
      total.value = typeof data.total === 'number' ? data.total : batch.length
      synonymsUsed.value = Array.isArray(data.synonyms_used) ? data.synonyms_used : []
      items.value = batch
      currentPage.value = batch.length > 0 ? 1 : 0
    } else {
      if (typeof data.total === 'number' && data.total >= 0) {
        total.value = data.total
      }
      const seen = new Set(items.value.map((x) => x.item_id))
      const fresh = batch.filter((x) => !seen.has(x.item_id))
      items.value = [...items.value, ...fresh]
      if (batch.length > 0) currentPage.value += 1
    }

    nextCursor.value = data.next_cursor || ''
    hasMore.value =
      typeof data.has_more === 'boolean'
        ? data.has_more
        : Boolean(nextCursor.value) || (total.value !== null && items.value.length < total.value)
  } catch (e) {
    if (seq !== fetchSeq) return
    if (append) {
      loadError.value = e.message || '网络异常'
    } else {
      initialError.value = e.message || '网络异常'
      toast('检索美妆商品失败：' + e.message, 'error')
    }
  } finally {
    if (seq === fetchSeq) {
      loading.value = false
      loadingMore.value = false
      await nextTick()
      maybeLoadIfSentinelVisible()
    }
  }
}

function retryLoadMore() {
  loadError.value = ''
  fetchResults(true)
}

function updateFilter(patch) {
  const next = { ...filters, ...patch }
  const query = {}
  if (next.q) query.q = next.q
  if (next.category) query.category = next.category
  if (next.brand) query.brand = next.brand
  if (next.tag) query.tag = next.tag
  if (next.has_price === '1') query.has_price = '1'
  if (next.sort && next.sort !== 'default') query.sort = next.sort
  if (next.min_rating) query.min_rating = next.min_rating
  if (next.min_price) query.min_price = next.min_price
  if (next.max_price) query.max_price = next.max_price
  router.push({ path: '/search', query })
}

function applyPricePreset(pr) {
  if (isPricePresetActive(pr)) {
    updateFilter({ min_price: '', max_price: '' })
  } else {
    updateFilter({ min_price: pr.min, max_price: pr.max })
  }
}

function isPricePresetActive(pr) {
  return filters.min_price === pr.min && filters.max_price === pr.max
}

function applyCustomPrice() {
  priceTouched.value = true
  if (customPriceError.value) return
  updateFilter({
    min_price: String(customMin.value ?? '').trim(),
    max_price: String(customMax.value ?? '').trim(),
  })
}

function clearAllFilters() {
  router.push({ path: '/search', query: {} })
}

watch(sentinelRef, (el) => {
  if (observer) {
    observer.disconnect()
    observer = null
  }
  if (!el) return
  observer = new IntersectionObserver(
    (entries) => {
      if (route.name !== 'search' || hasBlockingModal.value) return
      if (entries.some((entry) => entry.isIntersecting)) {
        fetchResults(true)
      }
    },
    { rootMargin: '260px 0px' }
  )
  observer.observe(el)
})

watch(
  () => [route.name, route.fullPath],
  ([name, fullPath]) => {
    if (name !== 'search') return
    if (fullPath === lastRouteKey && items.value.length) return
    lastRouteKey = fullPath
    syncFromRoute()
    fetchResults(false)
  },
  { immediate: true }
)

onMounted(() => {
  loadFacets()
})

onActivated(() => {
  loadFacets()
})

onBeforeUnmount(() => {
  if (observer) {
    observer.disconnect()
    observer = null
  }
})
</script>
