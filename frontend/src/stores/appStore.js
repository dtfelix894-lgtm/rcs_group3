import { computed, reactive, ref } from 'vue'
import {
  api,
  apiBatchProducts,
  apiClearCart,
  apiCreateAddress,
  apiDeleteAddress,
  apiFacets,
  apiGetAddresses,
  apiGetCart,
  apiPutCartItem,
  apiReportBehavior,
  apiReportBehaviorBeacon,
  apiSyncCart,
  apiUndoDislike,
  apiUpdateAddress,
} from '../api/client'

export const CATEGORY_EMOJI = {
  '护肤': '🧴',
  '彩妆': '💄',
  '美发护发': '💇',
  '香水香氛': '🌸',
  '美甲': '💅',
  '身体沐浴': '🛁',
  '口腔护理': '🦷',
  '剃须脱毛': '🪒',
  '假发发饰': '🎀',
  '美容工具及其他': '🧰',
}

export const INTEREST_CATEGORIES = Object.keys(CATEGORY_EMOJI)

export const PLACEHOLDER_IMG =
  'data:image/svg+xml;utf8,' +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="300" viewBox="0 0 300 300">' +
      '<rect width="100%" height="100%" fill="#f7f7f7"/>' +
      '<rect x="98" y="82" width="104" height="104" rx="14" fill="#eaeded" stroke="#d5d9d9" stroke-width="2"/>' +
      '<circle cx="132" cy="118" r="11" fill="#cbd5e1"/>' +
      '<path d="M110 168 L138 136 L158 154 L174 140 L192 168 Z" fill="#cbd5e1"/>' +
      '<text x="50%" y="216" fill="#767676" font-family="Arial,sans-serif" font-size="14" text-anchor="middle">暂无商品图片</text>' +
      '</svg>'
  )

const CART_KEY = 'zhixuan_beauty_cart'
const RECENT_KEY = 'zhixuan_recently_viewed'
const SEARCH_HIST_KEY = 'zhixuan_search_history'
const COMPARE_KEY = 'zhixuan_compare_ids'
const LOCATION_KEY = 'zhixuan_delivery_location'

function loadJsonStorage(key, fallback) {
  try {
    const raw = localStorage.getItem(key)
    if (!raw) return fallback
    const parsed = JSON.parse(raw)
    return parsed ?? fallback
  } catch {
    return fallback
  }
}

function saveJsonStorage(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch {
    // ignore storage quota errors
  }
}

// ----------------------------------------------------------------------------
// 单例响应式 Store
// ----------------------------------------------------------------------------
export const authToken = ref(localStorage.getItem('recsys_token') || '')
export const authUser = ref(null)
export const users = ref([])
export const currentUserId = ref(localStorage.getItem('recsys_user') || 'cold_start_user')
export const titleLang = ref(localStorage.getItem('recsys_lang') || 'zh')

export const categories = ref([])
export const facets = reactive({ brands: [], tags: [] })
export const facetsLoading = ref(false)
export const hotItems = ref([])
export const hotLoading = ref(false)
export const hotError = ref('')
export const showcase = reactive({ quad_cards: [], dept_cards: [], shelves: [] })
export const showcaseLoading = ref(false)
export const showcaseError = ref('')

export const rec = reactive({
  is_cold_start: true,
  cold_start_strategy: 'global_hot',
  preferred_categories: [],
  based_on_count: 0,
  pipeline_info: null,
  items: [],
})
export const recLoading = ref(false)
export const recError = ref('')
export const recDirty = ref(false)
export const customBehaviorWeights = reactive({
  pv: 1.0,
  fav: 2.0,
  cart: 3.0,
  buy: 4.0,
})
export const useCustomWeights = ref(false)
let recToken = 0

function getOrCreateSessionId() {
  try {
    const key = 'zhixuan_behavior_sid'
    let sid = sessionStorage.getItem(key)
    if (!sid) {
      sid = 's_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2, 8)
      sessionStorage.setItem(key, sid)
    }
    return sid
  } catch {
    return 's_fallback'
  }
}

export const behaviorSessionId = getOrCreateSessionId()

export const cart = ref(
  (() => {
    const arr = loadJsonStorage(CART_KEY, [])
    return Array.isArray(arr) ? arr : []
  })()
)

// 最近浏览足迹（最多 12 条）
export const recentlyViewed = ref(
  (() => {
    const arr = loadJsonStorage(RECENT_KEY, [])
    return Array.isArray(arr) ? arr.slice(0, 12) : []
  })()
)

// 搜索历史（最多 10 条）
export const searchHistory = ref(
  (() => {
    const arr = loadJsonStorage(SEARCH_HIST_KEY, [])
    return Array.isArray(arr) ? arr.slice(0, 10) : []
  })()
)

// 横向对比（最多 4 件）
export const compareIds = ref(
  (() => {
    const arr = loadJsonStorage(COMPARE_KEY, [])
    return Array.isArray(arr) ? arr.slice(0, 4) : []
  })()
)
export const compareProducts = ref([])
export const compareLoading = ref(false)
export const compareError = ref('')

// 商品详情悬停预加载缓存（key -> { data, ts }）
export const productPrefetchCache = new Map()
const PREFETCH_TTL = 60_000
const inflightPrefetch = new Set()

// 弹窗/抽屉状态（4 层锁控制）
export const drawerOpen = ref(false)
export const prefModalOpen = ref(false)
export const demoUserModalOpen = ref(false)
export const locationModalOpen = ref(false)
export const labModalOpen = ref(false)
export const compareDrawerOpen = ref(false)
export const labTab = ref('data')
export const localOverlayCount = ref(0)

export function pushOverlay() {
  localOverlayCount.value += 1
}

export function popOverlay() {
  localOverlayCount.value = Math.max(0, localOverlayCount.value - 1)
}

export const hasBlockingModal = computed(
  () =>
    drawerOpen.value ||
    locationModalOpen.value ||
    prefModalOpen.value ||
    demoUserModalOpen.value ||
    labModalOpen.value ||
    compareDrawerOpen.value ||
    localOverlayCount.value > 0
)

// ----------------------------------------------------------------------------
// 配送地址与云端地址簿状态
// ----------------------------------------------------------------------------
export const DELIVERY_REGIONS = [
  '中国大陆',
  '中国香港',
  '中国台湾',
  '中国澳门',
  '美国 (United States)',
  '日本 (Japan)',
  '韩国 (South Korea)',
  '新加坡 (Singapore)',
  '英国 (United Kingdom)',
  '加拿大 (Canada)',
  '澳大利亚 (Australia)',
  '法国 (France)',
  '德国 (Germany)',
]

const CN_ZIP_PREFIX_CITY = {
  '100': '北京',
  '101': '北京',
  '102': '北京',
  '200': '上海',
  '201': '上海',
  '210': '南京',
  '215': '苏州',
  '300': '天津',
  '310': '杭州',
  '350': '福州',
  '361': '厦门',
  '400': '重庆',
  '410': '长沙',
  '430': '武汉',
  '450': '郑州',
  '510': '广州',
  '518': '深圳',
  '610': '成都',
  '710': '西安',
}

function loadDeliveryLocation() {
  const fallback = {
    region: '中国大陆',
    zip: '',
    label: '中国大陆',
    selectedAddressId: '',
    savedAddresses: [],
  }
  const parsed = loadJsonStorage(LOCATION_KEY, null)
  if (!parsed || typeof parsed !== 'object') return fallback
  return {
    ...fallback,
    ...parsed,
    savedAddresses: Array.isArray(parsed?.savedAddresses) ? parsed.savedAddresses : [],
  }
}

export const deliveryLocation = reactive(loadDeliveryLocation())
export const cloudAddresses = ref([])
export const addressesLoading = ref(false)
export const addressesError = ref('')

function persistDeliveryLocation() {
  saveJsonStorage(LOCATION_KEY, { ...deliveryLocation })
}

function formatAddressShortLabel(addr) {
  const region = (addr.region || addr.city || '中国大陆').trim()
  const zip = (addr.zip_code || addr.zip || '').trim()
  const labelPrefix = addr.label && addr.label !== '默认' ? `${addr.label} · ` : ''
  return `${labelPrefix}${region}${zip ? ' ' + zip : ''}`
}

export function setDeliveryRegion(region) {
  const clean = (region || '').trim() || '中国大陆'
  deliveryLocation.region = clean
  deliveryLocation.zip = ''
  deliveryLocation.selectedAddressId = ''
  deliveryLocation.label = clean
  persistDeliveryLocation()
}

export function previewDeliveryZip(rawZip) {
  const zip = (rawZip || '').trim()
  if (!zip) {
    return {
      ok: false,
      empty: true,
      message: '请输入 6 位中国邮编（如 200000）或 5 位美国邮编（如 94105）',
    }
  }
  if (!/^\d+$/.test(zip)) {
    return { ok: false, empty: false, message: '邮编仅支持纯数字' }
  }
  if (/^\d{6}$/.test(zip)) {
    const city = CN_ZIP_PREFIX_CITY[zip.slice(0, 3)]
    return {
      ok: true,
      region: '中国大陆',
      zip,
      label: city ? `${city} ${zip}` : `中国大陆 ${zip}`,
    }
  }
  if (/^\d{5}$/.test(zip)) {
    return {
      ok: true,
      region: '美国 (United States)',
      zip,
      label: `美国 ${zip}`,
    }
  }
  return {
    ok: false,
    empty: false,
    message: '请输入 6 位中国邮编（如 200000）或 5 位美国邮编（如 94105）',
  }
}

export function applyDeliveryZip(rawZip) {
  const res = previewDeliveryZip(rawZip)
  if (!res.ok) return { ok: false, message: res.message }
  deliveryLocation.region = res.region
  deliveryLocation.zip = res.zip
  deliveryLocation.selectedAddressId = ''
  deliveryLocation.label = res.label
  persistDeliveryLocation()
  return { ok: true, label: res.label }
}

export function selectSavedAddress(addr) {
  if (!addr) return
  deliveryLocation.region = addr.region || addr.city || '中国大陆'
  deliveryLocation.zip = addr.zip_code || addr.zip || ''
  deliveryLocation.selectedAddressId = addr.id
  deliveryLocation.label = formatAddressShortLabel(addr)
  persistDeliveryLocation()
}

function syncAddressesToLocation(list) {
  cloudAddresses.value = list
  deliveryLocation.savedAddresses = list
  if (!list.length) {
    if (typeof deliveryLocation.selectedAddressId === 'number') {
      deliveryLocation.selectedAddressId = ''
      deliveryLocation.label = deliveryLocation.region || '中国大陆'
    }
    persistDeliveryLocation()
    return
  }
  const existing = list.find((a) => String(a.id) === String(deliveryLocation.selectedAddressId))
  const def = existing || list.find((a) => a.is_default) || list[0]
  if (def) {
    selectSavedAddress(def)
  } else {
    persistDeliveryLocation()
  }
}

export async function loadCloudAddresses() {
  if (!authToken.value || !authUser.value) {
    cloudAddresses.value = []
    return []
  }
  addressesLoading.value = true
  addressesError.value = ''
  try {
    const res = await apiGetAddresses()
    const list = Array.isArray(res) ? res : res.items || []
    syncAddressesToLocation(list)
    return list
  } catch (e) {
    addressesError.value = e.message || '地址加载失败'
    if (e.status === 401) {
      clearSession()
    }
    return []
  } finally {
    addressesLoading.value = false
  }
}

export async function createCloudAddress(payload) {
  const res = await apiCreateAddress(payload)
  const list = Array.isArray(res?.items) ? res.items : await loadCloudAddresses()
  if (Array.isArray(res?.items)) {
    syncAddressesToLocation(list)
  }
  if (res?.id) {
    const created = list.find((a) => a.id === res.id) || res
    selectSavedAddress(created)
  }
  return res
}

export async function updateCloudAddress(addrId, payload) {
  const res = await apiUpdateAddress(addrId, payload)
  const list = Array.isArray(res?.items) ? res.items : await loadCloudAddresses()
  if (Array.isArray(res?.items)) {
    syncAddressesToLocation(list)
  }
  return res
}

export async function deleteCloudAddress(addrId) {
  await apiDeleteAddress(addrId)
  await loadCloudAddresses()
}

export function addSavedAddress(addr) {
  const recipient = (addr?.recipient || '').trim()
  const region = (addr?.region || addr?.city || '').trim()
  const detail = (addr?.detail || '').trim()
  const zip = (addr?.zip_code || addr?.zip || '').trim()
  if (!recipient || !region || !detail) {
    return { ok: false, message: '请完整填写收件人、地区和详细地址' }
  }
  const entry = {
    id: 'addr_' + Date.now().toString(36),
    label: addr?.label || '默认',
    recipient,
    region,
    city: region,
    detail,
    zip_code: zip,
    zip,
    phone: (addr?.phone || '').trim(),
    is_default: Boolean(addr?.is_default),
  }
  deliveryLocation.savedAddresses.unshift(entry)
  selectSavedAddress(entry)
  return { ok: true, entry }
}

// ----------------------------------------------------------------------------
// Toast & 用户衍生计算属性
// ----------------------------------------------------------------------------
export const toasts = ref([])
let toastSeq = 0

export const currentUser = computed(() =>
  users.value.find((u) => u.user_id === currentUserId.value)
)
export const isColdStartAccount = computed(() =>
  Boolean(currentUser.value && currentUser.value.is_cold_start_account)
)
export const isMyAccount = computed(() =>
  Boolean(authUser.value && currentUserId.value === authUser.value.user_id)
)
export const isDemoView = computed(() =>
  Boolean(authUser.value && currentUserId.value !== authUser.value.user_id)
)

export const groupedUsers = computed(() => {
  const map = new Map()
  for (const u of users.value) {
    const g = u.group || (u.is_cold_start_account ? '🌱 新用户冷启动' : '👤 演示账号')
    if (!map.has(g)) map.set(g, [])
    map.get(g).push(u)
  }
  return Array.from(map.entries()).map(([label, items]) => ({ label, items }))
})

export const cartCount = computed(() =>
  cart.value.reduce((sum, it) => sum + (it.qty || 1), 0)
)
export const cartSelectedCount = computed(() =>
  cart.value.filter((it) => it.selected !== false).reduce((sum, it) => sum + (it.qty || 1), 0)
)
export const cartSubtotal = computed(() =>
  cart.value
    .filter((it) => it.selected !== false)
    .reduce((sum, it) => sum + (it.price != null ? Number(it.price) : 0) * (it.qty || 1), 0)
)

// ----------------------------------------------------------------------------
// 工具函数
// ----------------------------------------------------------------------------
export function dismissToast(id) {
  toasts.value = toasts.value.filter((t) => t.id !== id)
}

export function toast(msg, type = 'ok', ms = 3200, action = null) {
  const id = ++toastSeq
  toasts.value.push({ id, msg, type, action })
  setTimeout(() => {
    dismissToast(id)
  }, ms)
  return id
}

export function trackBehavior(itemId, behaviorType, extra = {}) {
  const uid = currentUserId.value
  if (!uid || !itemId || !behaviorType) return Promise.resolve(null)
  recDirty.value = true
  return apiReportBehavior({
    user_id: uid,
    item_id: itemId,
    behavior_type: behaviorType,
    dwell_ms: Math.max(0, Math.round(Number(extra.dwell_ms) || 0)),
    session_id: behaviorSessionId,
    meta: extra.meta || {},
  })
    .then((res) => {
      if (res && typeof res.interaction_count === 'number') {
        setUserCount(res.interaction_count, uid)
      }
      return res
    })
    .catch(() => null)
}

export function trackBehaviorBeacon(itemId, behaviorType, extra = {}) {
  const uid = currentUserId.value
  if (!uid || !itemId || !behaviorType) return
  recDirty.value = true
  apiReportBehaviorBeacon({
    user_id: uid,
    item_id: itemId,
    behavior_type: behaviorType,
    dwell_ms: Math.max(0, Math.round(Number(extra.dwell_ms) || 0)),
    session_id: behaviorSessionId,
    meta: extra.meta || {},
  })
}

export async function dismissRecommendedItem(item) {
  if (!item?.item_id) return
  const uid = currentUserId.value
  const iid = item.item_id
  const shortName = primaryTitle(item).slice(0, 18)
  rec.items = (rec.items || []).filter((x) => x.item_id !== iid)
  try {
    await apiReportBehavior({
      user_id: uid,
      item_id: iid,
      behavior_type: 'dislike',
      session_id: behaviorSessionId,
      meta: { source: 'home_rec_card', sub_category: item.sub_category || '', brand: item.brand || '' },
    })
    recDirty.value = true
    toast(`已隐藏「${shortName}」，将减少同类/同品牌推荐`, 'ok', 5000, {
      label: '撤销',
      onClick: async () => {
        try {
          await apiUndoDislike(iid, uid)
          toast('已撤销「不感兴趣」标记，正在恢复推荐')
          loadRecommend()
        } catch {
          toast('撤销失败，请稍后重试', 'error')
        }
      },
    })
  } catch (e) {
    toast('操作失败：' + (e.message || '请稍后重试'), 'error')
    loadRecommend()
  }
}

export function onImgError(e) {
  if (e?.target && e.target.src !== PLACEHOLDER_IMG) {
    e.target.src = PLACEHOLDER_IMG
  }
}

export function primaryTitle(item) {
  if (!item) return ''
  if (titleLang.value === 'en') return item.title || item.title_zh || ''
  return item.title_zh || item.title || ''
}

export function displayReason(item) {
  if (!item) return ''
  if (titleLang.value === 'en') return item.reason_en || item.reason || ''
  return item.reason || ''
}

export function setTitleLang(lang) {
  titleLang.value = lang
  localStorage.setItem('recsys_lang', lang)
}

export function fmtPrice(p) {
  return p == null ? '暂无报价' : '$' + Number(p).toFixed(2)
}

export function fmtNum(n) {
  const num = Number(n || 0)
  return num >= 10000 ? (num / 10000).toFixed(1) + '万' : String(num)
}

export function fmtTime(ts) {
  const num = Number(ts)
  const ms = num > 0 && num < 1e12 ? num * 1000 : num
  const d = new Date(ms)
  if (Number.isNaN(d.getTime())) return '—'
  const pad = (x) => String(x).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

// ----------------------------------------------------------------------------
// 最近浏览足迹 & 搜索历史 & 商品详情预加载 & 横向对比
// ----------------------------------------------------------------------------
export function recordRecentlyViewed(item) {
  if (!item?.item_id) return
  const compact = {
    item_id: item.item_id,
    title: item.title,
    title_zh: item.title_zh || item.title,
    price: item.price,
    avg_rating: item.avg_rating,
    rating_num: item.rating_num,
    category: item.category,
    sub_category: item.sub_category,
    brand: item.brand || '',
    tags: Array.isArray(item.tags) ? item.tags.slice(0, 4) : [],
    image_url: item.image_url,
    hot_score: item.hot_score,
    viewed_at: Date.now(),
  }
  const rest = recentlyViewed.value.filter((x) => x.item_id !== item.item_id)
  recentlyViewed.value = [compact, ...rest].slice(0, 12)
  saveJsonStorage(RECENT_KEY, recentlyViewed.value)
}

export function clearRecentlyViewed() {
  recentlyViewed.value = []
  saveJsonStorage(RECENT_KEY, [])
}

export function recordSearchHistory(q) {
  const clean = (q || '').trim()
  if (!clean) return
  const rest = searchHistory.value.filter((x) => x !== clean)
  searchHistory.value = [clean, ...rest].slice(0, 10)
  saveJsonStorage(SEARCH_HIST_KEY, searchHistory.value)
}

export function removeSearchHistoryItem(q) {
  searchHistory.value = searchHistory.value.filter((x) => x !== q)
  saveJsonStorage(SEARCH_HIST_KEY, searchHistory.value)
}

export function clearSearchHistory() {
  searchHistory.value = []
  saveJsonStorage(SEARCH_HIST_KEY, [])
}

export function getPrefetchedProduct(itemId) {
  const entry = productPrefetchCache.get(`${currentUserId.value}:${itemId}`)
  if (!entry) return null
  if (Date.now() - entry.ts > PREFETCH_TTL) {
    productPrefetchCache.delete(`${currentUserId.value}:${itemId}`)
    return null
  }
  return entry.data
}

export function prefetchProduct(itemId) {
  if (!itemId) return
  const key = `${currentUserId.value}:${itemId}`
  const existing = productPrefetchCache.get(key)
  if (existing && Date.now() - existing.ts < PREFETCH_TTL) return
  if (inflightPrefetch.has(key)) return
  inflightPrefetch.add(key)
  const uid = encodeURIComponent(currentUserId.value)
  api(`/api/products/${encodeURIComponent(itemId)}?user_id=${uid}`)
    .then((data) => {
      productPrefetchCache.set(key, { data, ts: Date.now() })
      if (productPrefetchCache.size > 40) {
        const oldestKey = productPrefetchCache.keys().next().value
        if (oldestKey) productPrefetchCache.delete(oldestKey)
      }
    })
    .catch(() => {
      // silent prefetch
    })
    .finally(() => {
      inflightPrefetch.delete(key)
    })
}

export function isInCompare(itemId) {
  return compareIds.value.includes(itemId)
}

export function toggleCompare(itemOrId) {
  const id = typeof itemOrId === 'string' ? itemOrId : itemOrId?.item_id
  if (!id) return
  const idx = compareIds.value.indexOf(id)
  if (idx >= 0) {
    compareIds.value = compareIds.value.filter((x) => x !== id)
    compareProducts.value = compareProducts.value.filter((x) => x.item_id !== id)
  } else {
    if (compareIds.value.length >= 4) {
      toast('最多同时对比 4 件美妆商品，请先移除 1 件', 'error')
      return
    }
    compareIds.value = [...compareIds.value, id]
    if (typeof itemOrId === 'object' && itemOrId?.title) {
      compareProducts.value = [
        ...compareProducts.value.filter((x) => x.item_id !== id),
        itemOrId,
      ]
    }
  }
  saveJsonStorage(COMPARE_KEY, compareIds.value)
}

export function removeCompareId(id) {
  compareIds.value = compareIds.value.filter((x) => x !== id)
  compareProducts.value = compareProducts.value.filter((x) => x.item_id !== id)
  saveJsonStorage(COMPARE_KEY, compareIds.value)
}

export function clearCompare() {
  compareIds.value = []
  compareProducts.value = []
  saveJsonStorage(COMPARE_KEY, [])
}

export async function loadCompareProducts() {
  if (!compareIds.value.length) {
    compareProducts.value = []
    return []
  }
  compareLoading.value = true
  compareError.value = ''
  try {
    const res = await apiBatchProducts(compareIds.value)
    const items = Array.isArray(res) ? res : res.items || []
    const byId = new Map(items.map((it) => [it.item_id, it]))
    compareProducts.value = compareIds.value.map((id) => byId.get(id)).filter(Boolean)
    return compareProducts.value
  } catch (e) {
    compareError.value = e.message || '对比数据加载失败'
    return compareProducts.value
  } finally {
    compareLoading.value = false
  }
}

export function openCompareDrawer() {
  if (compareIds.value.length < 2) {
    toast('请至少勾选 2 件商品进行对比', 'error')
    return
  }
  compareDrawerOpen.value = true
  loadCompareProducts()
}

// ----------------------------------------------------------------------------
// 购物车操作（本地 + 登录态云端实时同步）
// ----------------------------------------------------------------------------
function persistCart() {
  saveJsonStorage(CART_KEY, cart.value)
}

function mergeCloudCartItems(cloudItems) {
  const prevSelected = new Map(cart.value.map((it) => [it.item_id, it.selected !== false]))
  cart.value = (cloudItems || []).map((it) => ({
    item_id: it.item_id,
    title: it.title,
    title_zh: it.title_zh || it.title,
    image_url: it.image_url,
    price: it.price,
    sub_category: it.sub_category,
    brand: it.brand || '',
    tags: Array.isArray(it.tags) ? it.tags : [],
    avg_rating: it.avg_rating,
    rating_num: it.rating_num,
    qty: Math.max(1, Math.min(99, Number(it.qty) || 1)),
    selected: prevSelected.has(it.item_id) ? prevSelected.get(it.item_id) : true,
  }))
  persistCart()
}

export async function syncCartAfterAuth() {
  if (!authToken.value || !authUser.value) return
  try {
    let res
    if (cart.value.length) {
      res = await apiSyncCart(cart.value)
    } else {
      res = await apiGetCart()
    }
    mergeCloudCartItems(res?.items || [])
  } catch (e) {
    if (e.status === 401) {
      clearSession()
    }
  }
}

export function addToCart(item, qty = 1) {
  if (!item?.item_id) return
  const count = Math.max(1, Math.min(20, Number(qty) || 1))
  const existing = cart.value.find((c) => c.item_id === item.item_id)
  let nextQty = count
  if (existing) {
    nextQty = Math.min(99, (existing.qty || 1) + count)
    existing.qty = nextQty
    existing.selected = true
  } else {
    cart.value.unshift({
      item_id: item.item_id,
      title: item.title,
      title_zh: item.title_zh || item.title,
      image_url: item.image_url,
      price: item.price,
      sub_category: item.sub_category,
      brand: item.brand || '',
      tags: Array.isArray(item.tags) ? item.tags : [],
      avg_rating: item.avg_rating,
      rating_num: item.rating_num,
      qty: count,
      selected: true,
    })
  }
  persistCart()
  recDirty.value = true
  if (authToken.value && authUser.value) {
    apiPutCartItem(item.item_id, nextQty).catch((e) => {
      if (e.status === 401) clearSession()
    })
  } else {
    // 非登录体验/冷启动账号也实时上报 cart 行为，驱动秒级加购意图推荐
    trackBehavior(item.item_id, 'cart', { meta: { qty: nextQty, source: 'guest_cart' } })
  }
  toast(`已加入购物车：${primaryTitle(item).slice(0, 26)}${primaryTitle(item).length > 26 ? '…' : ''}`)
}

export function updateCartQty(itemId, qty) {
  const target = cart.value.find((c) => c.item_id === itemId)
  if (!target) return
  const nextQty = Math.max(1, Math.min(99, Number(qty) || 1))
  target.qty = nextQty
  persistCart()
  if (authToken.value && authUser.value) {
    apiPutCartItem(itemId, nextQty).catch((e) => {
      if (e.status === 401) clearSession()
    })
  }
}

export function toggleCartItem(itemId) {
  const target = cart.value.find((c) => c.item_id === itemId)
  if (!target) return
  target.selected = target.selected === false
  persistCart()
}

export function toggleSelectAll(val) {
  for (const item of cart.value) {
    item.selected = val
  }
  persistCart()
}

export function removeFromCart(itemId) {
  cart.value = cart.value.filter((c) => c.item_id !== itemId)
  persistCart()
  if (authToken.value && authUser.value) {
    apiPutCartItem(itemId, 0).catch((e) => {
      if (e.status === 401) clearSession()
    })
  }
}

export function clearSelectedCart(syncRemote = true) {
  const removedIds = cart.value.filter((c) => c.selected !== false).map((c) => c.item_id)
  const remaining = cart.value.filter((c) => c.selected === false)
  cart.value = remaining
  persistCart()
  if (syncRemote && authToken.value && authUser.value && removedIds.length) {
    if (!remaining.length) {
      apiClearCart().catch(() => {})
    } else {
      for (const id of removedIds) {
        apiPutCartItem(id, 0).catch(() => {})
      }
    }
  }
}

// ----------------------------------------------------------------------------
// 认证、用户与推荐状态同步
// ----------------------------------------------------------------------------
export function upsertAuthUserInList(u) {
  if (!u) return
  const entry = { ...u, group: '🙋 我的账号' }
  const idx = users.value.findIndex((x) => x.user_id === u.user_id)
  if (idx >= 0) {
    users.value[idx] = { ...users.value[idx], ...entry }
  } else {
    users.value.unshift(entry)
  }
}

export function clearSession() {
  authToken.value = ''
  localStorage.removeItem('recsys_token')
  if (authUser.value) {
    users.value = users.value.filter((x) => x.user_id !== authUser.value.user_id)
  }
  authUser.value = null
  cloudAddresses.value = []
  deliveryLocation.savedAddresses = []
  deliveryLocation.selectedAddressId = ''
  deliveryLocation.label = deliveryLocation.zip
    ? `${deliveryLocation.region} ${deliveryLocation.zip}`
    : deliveryLocation.region || '中国大陆'
  persistDeliveryLocation()
}

export function setUserCount(n, targetUid = currentUserId.value) {
  const u = users.value.find((x) => x.user_id === targetUid)
  if (u) u.interaction_count = n
  if (authUser.value && authUser.value.user_id === targetUid) {
    authUser.value.interaction_count = n
  }
}

export async function restoreSession() {
  if (!authToken.value) return
  try {
    authUser.value = await api('/api/auth/me')
    await Promise.all([syncCartAfterAuth(), loadCloudAddresses()])
  } catch {
    clearSession()
    const savedUid = localStorage.getItem('recsys_user')
    if (savedUid && savedUid.startsWith('u_')) {
      currentUserId.value = 'cold_start_user'
      localStorage.setItem('recsys_user', 'cold_start_user')
    }
    toast('登录已过期，已恢复默认浏览视角', 'error')
  }
}

export async function loadUsers() {
  users.value = await api('/api/users/sample')
  if (authUser.value) {
    upsertAuthUserInList(authUser.value)
  }
  if (!users.value.some((u) => u.user_id === currentUserId.value) && users.value.length) {
    currentUserId.value = users.value[0].user_id
  }
}

export async function loadCategories() {
  try {
    categories.value = await api('/api/categories')
  } catch {
    // non-fatal
  }
}

export async function loadFacets(force = false) {
  if (facetsLoading.value) return
  if (!force && (facets.brands.length || facets.tags.length)) return
  facetsLoading.value = true
  try {
    const res = await apiFacets(force)
    facets.brands = Array.isArray(res?.brands) ? res.brands : []
    facets.tags = Array.isArray(res?.tags) ? res.tags : []
  } catch {
    // non-fatal
  } finally {
    facetsLoading.value = false
  }
}

export async function loadHot(limit = 12) {
  hotLoading.value = true
  hotError.value = ''
  try {
    hotItems.value = await api(`/api/products/hot?limit=${limit}`)
  } catch (e) {
    hotError.value = e.message || '热门榜单加载失败'
    toast('热门榜单加载失败：' + e.message, 'error')
  } finally {
    hotLoading.value = false
  }
}

export async function loadShowcase(force = false) {
  if (!force && showcase.quad_cards.length) return
  showcaseLoading.value = true
  showcaseError.value = ''
  try {
    const data = await api('/api/home/beauty-showcase')
    Object.assign(showcase, data)
  } catch (e) {
    showcaseError.value = e.message || '美妆橱窗加载失败'
    toast('美妆橱窗加载失败：' + e.message, 'error')
  } finally {
    showcaseLoading.value = false
  }
}

export async function loadRecommend(weightOverrides = null) {
  const token = ++recToken
  const uid = currentUserId.value
  recLoading.value = true
  recError.value = ''
  const params = new URLSearchParams({ limit: '12' })
  const wSrc = weightOverrides || (useCustomWeights.value ? customBehaviorWeights : null)
  if (wSrc) {
    if (wSrc.pv != null) params.set('w_pv', String(wSrc.pv))
    if (wSrc.fav != null) params.set('w_fav', String(wSrc.fav))
    if (wSrc.cart != null) params.set('w_cart', String(wSrc.cart))
    if (wSrc.buy != null) params.set('w_buy', String(wSrc.buy))
  }
  try {
    const data = await api(`/api/recommend/user/${encodeURIComponent(uid)}?${params}`)
    if (token !== recToken) return
    Object.assign(rec, data)
    recDirty.value = false
  } catch (e) {
    if (token === recToken) {
      recError.value = e.message || '推荐加载失败'
      toast('推荐加载失败：' + e.message, 'error')
    }
  } finally {
    if (token === recToken) recLoading.value = false
  }
}

export function onUserChange(silent = false) {
  localStorage.setItem('recsys_user', currentUserId.value)
  rec.items = []
  loadRecommend()
  if (!silent) {
    toast(`已切换账号视角：${currentUser.value ? currentUser.value.username : currentUserId.value}`)
  }
}

export function selectUserObject(u) {
  if (!users.value.some((x) => x.user_id === u.user_id)) {
    users.value.push({ ...u, group: u.group || '🎲 随机/搜索用户' })
  }
  currentUserId.value = u.user_id
  onUserChange()
}

export async function pickRandomUser(tier = 'any') {
  try {
    const u = await api(`/api/users/random?tier=${encodeURIComponent(tier)}`)
    selectUserObject(u)
  } catch (e) {
    toast('随机抽取用户失败：' + e.message, 'error')
  }
}

export async function applyLoginSuccess(res, msg) {
  authToken.value = res.token
  localStorage.setItem('recsys_token', res.token)
  authUser.value = res.user
  upsertAuthUserInList(res.user)
  currentUserId.value = res.user.user_id
  onUserChange(true)
  toast(msg)
  await Promise.all([syncCartAfterAuth(), loadCloudAddresses()])
}

export function backToMyAccount() {
  if (!authUser.value) return
  upsertAuthUserInList(authUser.value)
  currentUserId.value = authUser.value.user_id
  onUserChange(true)
  toast(`已切回本人账号：${authUser.value.username}`)
}

export function logout() {
  clearSession()
  const cold = users.value.find((u) => u.user_id === 'cold_start_user') || users.value[0]
  currentUserId.value = cold ? cold.user_id : 'cold_start_user'
  onUserChange(true)
  toast('已退出登录（本地购物车已保留）')
}

export async function resetAccountInteractions(targetUid = null) {
  const uid = typeof targetUid === 'string' ? targetUid : currentUserId.value
  const msg =
    uid === 'cold_start_user'
      ? '确定清空冷启动测试账号的全部行为，恢复为新用户状态吗？'
      : '确定清空您当前账号的全部打分与收藏记录，恢复为冷启动推荐吗？'
  if (!window.confirm(msg)) return false
  try {
    await api(`/api/users/${encodeURIComponent(uid)}/interactions`, { method: 'DELETE' })
    setUserCount(0, uid)
    toast(uid === 'cold_start_user' ? '已重置冷启动测试账号' : '已清空全部交互行为，恢复冷启动推荐')
    if (uid === currentUserId.value) loadRecommend()
    return true
  } catch (e) {
    if (e.status === 401) {
      clearSession()
      toast('登录已过期，请重新登录', 'error')
    } else {
      toast('重置失败：' + e.message, 'error')
    }
    return false
  }
}

export function openLab(tab = 'data') {
  labTab.value = tab
  labModalOpen.value = true
}

let initialized = false
export async function initApp() {
  if (initialized) return
  initialized = true
  loadCategories()
  loadFacets()
  loadHot(12)
  loadShowcase()
  await restoreSession()
  try {
    await loadUsers()
  } catch (e) {
    toast('用户初始化失败：' + e.message, 'error')
  }
  loadRecommend()
}
