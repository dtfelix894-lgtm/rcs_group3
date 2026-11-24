<template>
  <header class="w-full select-none">
    <!-- ===================== 第一行主顶栏 (#131921) ===================== -->
    <div class="bg-[#131921] text-white">
      <div class="max-w-[1500px] mx-auto px-2 sm:px-3 py-1.5 flex items-center gap-1.5 md:gap-2.5 flex-wrap md:flex-nowrap">
        <!-- 品牌 Logo + 经典橙色微笑弧线 -->
        <router-link
          to="/"
          class="amz-nav-item px-2 py-1 flex flex-col items-start shrink-0 leading-none"
        >
          <div class="flex items-baseline gap-0.5">
            <span class="text-[19px] font-bold tracking-tight text-white">智选美妆</span>
            <span class="text-[12px] font-bold text-[#FF9900]">.beauty</span>
          </div>
          <svg class="w-20 h-3 -mt-0.5" viewBox="0 0 100 16" fill="none">
            <path d="M8 4 Q48 15 88 4" stroke="#FF9900" stroke-width="2.6" stroke-linecap="round" />
            <path d="M83 2 L90 4 L86 10" stroke="#FF9900" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </router-link>

        <!-- 配送地址选择入口 -->
        <button
          type="button"
          @click="locationModalOpen = true"
          class="amz-nav-item hidden sm:flex items-center gap-1.5 px-2 py-1 text-left shrink-0"
          title="点击选择您的配送地点或输入邮编"
        >
          <svg class="w-4 h-4 text-white shrink-0 mt-1" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 21s-7-5.686-7-11a7 7 0 1114 0c0 5.314-7 11-7 11z" />
            <circle cx="12" cy="10" r="2.5" />
          </svg>
          <div class="leading-tight">
            <div class="text-[11px] text-[#CCCCCC]">配送至</div>
            <div class="text-[13px] font-bold text-white max-w-[130px] truncate">
              {{ deliveryLocation.label }}
            </div>
          </div>
        </button>

        <!-- Amazon 标志性三段式搜索栏 + 防抖联想 & 搜索历史下拉 -->
        <div
          class="order-last md:order-none w-full md:w-auto md:flex-1 relative"
          @click.stop
        >
          <form
            @submit.prevent="submitSearch"
            class="flex h-[40px] rounded-[4px] overflow-hidden bg-white focus-within:ring-[3px] focus-within:ring-[#FF9900]"
          >
            <select
              v-model="searchCategory"
              aria-label="美妆分类筛选"
              class="bg-[#E6E6E6] hover:bg-[#D4D4D4] text-[#555555] text-xs px-2.5 border-r border-[#CDCDCD] outline-none cursor-pointer max-w-[112px] shrink-0"
            >
              <option value="">全美妆</option>
              <option v-for="c in INTEREST_CATEGORIES" :key="c" :value="c">
                {{ c }}
              </option>
            </select>
            <input
              v-model.trim="searchQuery"
              @focus="onSearchFocus"
              @input="onSearchInput"
              @keydown.esc="dropdownOpen = false"
              type="text"
              maxlength="100"
              autocomplete="off"
              placeholder="搜索美妆好物：防晒、口红、面霜、CeraVe、serum…"
              class="flex-1 min-w-0 px-3 text-[14px] text-[#0F1111] outline-none placeholder:text-[#767676]"
            />
            <button
              v-if="searchQuery"
              type="button"
              @click="clearSearchInput"
              class="px-2 text-[#565959] hover:text-[#0F1111] text-xs"
              title="清空关键词"
            >
              ✕
            </button>
            <button
              type="submit"
              aria-label="搜索"
              class="w-[46px] bg-[#FEBD69] hover:bg-[#F3A847] text-[#131921] flex items-center justify-center shrink-0 transition-colors"
            >
              <svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="2.4" viewBox="0 0 24 24">
                <circle cx="11" cy="11" r="7" />
                <path stroke-linecap="round" d="m20 20-3.5-3.5" />
              </svg>
            </button>
          </form>

          <!-- 搜索联想 & 历史下拉 -->
          <div
            v-if="showDropdown"
            class="absolute left-0 right-0 top-full mt-1 bg-white text-[#0F1111] rounded-[4px] shadow-2xl border border-[#D5D9D9] z-50 max-h-[72vh] overflow-y-auto"
          >
            <!-- 搜索历史（输入为空或未出联想时展示） -->
            <div v-if="!searchQuery && searchHistory.length" class="p-3 border-b border-[#E7E7E7]">
              <div class="flex items-center justify-between text-xs text-[#565959] mb-2">
                <span class="font-bold text-[#0F1111]">最近搜索历史</span>
                <button
                  type="button"
                  @click="clearSearchHistory"
                  class="text-[#007185] hover:text-[#C7511F] hover:underline"
                >
                  清空历史
                </button>
              </div>
              <div class="flex flex-wrap gap-1.5">
                <div
                  v-for="term in searchHistory"
                  :key="'sh-' + term"
                  class="inline-flex items-center rounded-full bg-[#F0F2F2] hover:bg-[#E3E6E6] text-xs text-[#0F1111] overflow-hidden"
                >
                  <button
                    type="button"
                    @click="pickHistoryTerm(term)"
                    class="px-2.5 py-1 hover:text-[#C7511F]"
                  >
                    🕒 {{ term }}
                  </button>
                  <button
                    type="button"
                    @click="removeSearchHistoryItem(term)"
                    class="pr-2 pl-0.5 py-1 text-[#767676] hover:text-[#C40000]"
                    aria-label="删除搜索历史"
                  >
                    ✕
                  </button>
                </div>
              </div>
            </div>

            <!-- 联想加载状态 -->
            <div v-if="searchQuery && suggestLoading" class="px-4 py-3 text-xs text-[#565959] flex items-center gap-2">
              <span class="inline-block w-3.5 h-3.5 border-2 border-[#FF9900] border-t-transparent rounded-full animate-spin" />
              <span>正在联想美妆词条与商品…</span>
            </div>

            <!-- 联想内容 -->
            <template v-else-if="searchQuery && suggestData">
              <!-- 品牌 / 分类 / 标签快捷入口 -->
              <div
                v-if="suggestData.brands?.length || suggestData.categories?.length || suggestData.tags?.length"
                class="p-3 border-b border-[#E7E7E7] space-y-2 bg-[#FAFAFA]"
              >
                <div v-if="suggestData.brands?.length" class="flex items-center flex-wrap gap-1.5 text-xs">
                  <span class="text-[#565959] font-medium shrink-0">品牌：</span>
                  <button
                    v-for="b in suggestData.brands"
                    :key="'sb-' + b.name"
                    type="button"
                    @click="pickBrand(b.name)"
                    class="px-2 py-0.5 rounded bg-white border border-[#D5D9D9] hover:border-[#FF9900] hover:text-[#C7511F]"
                  >
                    {{ b.name }}
                    <span v-if="b.count != null" class="text-[10px] text-[#767676]">({{ b.count }})</span>
                  </button>
                </div>
                <div v-if="suggestData.categories?.length" class="flex items-center flex-wrap gap-1.5 text-xs">
                  <span class="text-[#565959] font-medium shrink-0">分类：</span>
                  <button
                    v-for="c in suggestData.categories"
                    :key="'sc-' + c.name"
                    type="button"
                    @click="pickCategory(c.name)"
                    class="px-2 py-0.5 rounded bg-white border border-[#D5D9D9] hover:border-[#FF9900] hover:text-[#C7511F]"
                  >
                    {{ CATEGORY_EMOJI[c.name] || '' }} {{ c.name }}
                    <span v-if="c.count != null" class="text-[10px] text-[#767676]">({{ c.count }})</span>
                  </button>
                </div>
                <div v-if="suggestData.tags?.length" class="flex items-center flex-wrap gap-1.5 text-xs">
                  <span class="text-[#565959] font-medium shrink-0">功效：</span>
                  <button
                    v-for="t in suggestData.tags"
                    :key="'st-' + t.name"
                    type="button"
                    @click="pickTag(t.name)"
                    class="px-2 py-0.5 rounded bg-[#E6F4F7] border border-[#CFE7F0] text-[#007185] hover:bg-[#D5EEF4]"
                  >
                    # {{ t.name }}
                    <span v-if="t.count != null" class="text-[10px] opacity-75">({{ t.count }})</span>
                  </button>
                </div>
              </div>

              <!-- 匹配商品建议 -->
              <div v-if="suggestData.products?.length" class="divide-y divide-[#F0F2F2]">
                <button
                  v-for="p in suggestData.products"
                  :key="'sp-' + p.item_id"
                  type="button"
                  @click="pickProduct(p.item_id)"
                  class="w-full text-left px-3 py-2 flex items-center gap-3 hover:bg-[#F7F7F7] transition-colors"
                >
                  <img
                    :src="p.image_url"
                    @error="onImgError"
                    class="w-10 h-10 object-contain bg-[#F7F7F7] rounded p-0.5 shrink-0"
                  />
                  <div class="min-w-0 flex-1">
                    <div class="text-[13px] text-[#0F1111] truncate">{{ primaryTitle(p) }}</div>
                    <div class="text-[11px] text-[#565959] flex items-center gap-2">
                      <span v-if="p.brand" class="font-medium text-[#007185]">{{ p.brand }}</span>
                      <span v-if="p.sub_category">{{ p.sub_category }}</span>
                      <span v-if="p.avg_rating">★ {{ Number(p.avg_rating).toFixed(1) }}</span>
                    </div>
                  </div>
                  <div class="text-xs font-bold text-[#B12704] shrink-0">
                    {{ fmtPrice(p.price) }}
                  </div>
                </button>
              </div>
              <div
                v-else-if="!suggestData.brands?.length && !suggestData.categories?.length && !suggestData.tags?.length"
                class="px-4 py-3 text-xs text-[#565959]"
              >
                按回车直接全文检索「{{ searchQuery }}」（支持中英文美妆同义词扩展）
              </div>
            </template>
          </div>
        </div>

        <!-- 语言切换：中文 / 双语 / EN -->
        <div class="amz-nav-item hidden sm:flex items-center px-2 py-1.5 shrink-0">
          <select
            :value="titleLang"
            @change="setTitleLang($event.target.value)"
            aria-label="切换商品标题语言"
            class="bg-transparent text-white text-xs font-bold outline-none cursor-pointer"
          >
            <option value="zh" class="text-[#0F1111]">🇨🇳 中文</option>
            <option value="bi" class="text-[#0F1111]">🌐 双语</option>
            <option value="en" class="text-[#0F1111]">🇺🇸 EN</option>
          </select>
        </div>

        <!-- 账户与列表（含 Amazon 经典巨型下拉） -->
        <div class="relative shrink-0" @click.stop>
          <button
            type="button"
            @click="accountMenuOpen = !accountMenuOpen"
            class="amz-nav-item px-2 py-1 text-left leading-tight"
          >
            <div class="text-[11px] text-[#CCCCCC] max-w-[110px] truncate">
              您好，{{ authUser ? authUser.username : '请登录' }}
            </div>
            <div class="text-[13px] font-bold text-white flex items-center gap-0.5 whitespace-nowrap">
              <span>账户与列表</span>
              <span class="text-[10px] text-[#CCCCCC]">▾</span>
            </div>
          </button>

          <!-- 下拉菜单 -->
          <div
            v-if="accountMenuOpen"
            class="absolute right-0 mt-1.5 w-[320px] sm:w-[370px] bg-white text-[#0F1111] rounded-[3px] shadow-2xl border border-[#D5D9D9] z-50 overflow-hidden"
          >
            <!-- 顶部登录区 / 账号信息 -->
            <div class="p-4 border-b border-[#E7E7E7] bg-[#F7F7F7]">
              <template v-if="!authUser">
                <router-link
                  to="/auth/login"
                  @click="accountMenuOpen = false"
                  class="amz-btn-yellow block w-full py-1.5 rounded-[7px] text-center text-[13px] font-medium"
                >
                  立即登录
                </router-link>
                <div class="text-center text-xs text-[#565959] mt-2">
                  新顾客？
                  <router-link
                    to="/auth/register"
                    @click="accountMenuOpen = false"
                    class="text-[#007185] hover:text-[#C7511F] hover:underline font-medium"
                  >
                    免费注册（含美妆兴趣引导）
                  </router-link>
                </div>
              </template>
              <template v-else>
                <div class="flex items-center justify-between gap-2">
                  <div class="min-w-0">
                    <div class="text-sm font-bold text-[#0F1111] truncate">{{ authUser.username }}</div>
                    <div class="text-xs text-[#565959] font-mono">@{{ authUser.login_name }}</div>
                  </div>
                  <button
                    v-if="isDemoView"
                    type="button"
                    @click="accountMenuOpen = false; backToMyAccount()"
                    class="px-2.5 py-1 rounded bg-[#007185] text-white text-xs shrink-0"
                  >
                    回到本人
                  </button>
                </div>
                <div v-if="authUser.preferred_categories?.length" class="mt-2 flex flex-wrap gap-1">
                  <span
                    v-for="cat in authUser.preferred_categories"
                    :key="cat"
                    class="px-1.5 py-0.5 rounded bg-white border border-[#D5D9D9] text-[11px] text-[#0F1111]"
                  >
                    {{ CATEGORY_EMOJI[cat] || '' }} {{ cat }}
                  </span>
                </div>
              </template>
            </div>

            <!-- 双列导航 -->
            <div class="grid grid-cols-2 divide-x divide-[#E7E7E7] p-3 text-[13px]">
              <div class="pr-3 space-y-1.5">
                <div class="font-bold text-[#0F1111] mb-1.5">我的清单</div>
                <router-link
                  to="/orders"
                  @click="accountMenuOpen = false"
                  class="block text-[#444444] hover:text-[#C7511F] hover:underline"
                >
                  我的订单记录
                </router-link>
                <router-link
                  to="/wishlist"
                  @click="accountMenuOpen = false"
                  class="block text-[#444444] hover:text-[#C7511F] hover:underline"
                >
                  我的心愿单与足迹
                </router-link>
                <router-link
                  to="/cart"
                  @click="accountMenuOpen = false"
                  class="block text-[#444444] hover:text-[#C7511F] hover:underline"
                >
                  购物车 ({{ cartCount }})
                </router-link>
                <router-link
                  to="/account"
                  @click="accountMenuOpen = false"
                  class="block text-[#444444] hover:text-[#C7511F] hover:underline"
                >
                  个人中心与地址簿
                </router-link>
                <button
                  v-if="authUser"
                  type="button"
                  @click="accountMenuOpen = false; prefModalOpen = true"
                  class="block text-left text-[#444444] hover:text-[#C7511F] hover:underline"
                >
                  美妆兴趣偏好设置
                </button>
              </div>
              <div class="pl-3 space-y-1.5">
                <div class="font-bold text-[#0F1111] mb-1.5">账户与实验室</div>
                <button
                  type="button"
                  @click="accountMenuOpen = false; openLab('data')"
                  class="block text-left text-[#444444] hover:text-[#C7511F] hover:underline"
                >
                  数据全景与评测看板
                </button>
                <button
                  type="button"
                  @click="accountMenuOpen = false; demoUserModalOpen = true"
                  class="block text-left text-[#444444] hover:text-[#C7511F] hover:underline"
                >
                  41万用户演示探索器
                </button>
                <button
                  v-if="authUser || isColdStartAccount"
                  type="button"
                  @click="accountMenuOpen = false; resetAccountInteractions(authUser ? authUser.user_id : 'cold_start_user')"
                  class="block text-left text-[#C7511F] hover:underline"
                >
                  {{ authUser ? '重置我的交互行为' : '重置测试冷启动' }}
                </button>
                <button
                  v-if="authUser"
                  type="button"
                  @click="accountMenuOpen = false; logout()"
                  class="block text-left text-[#565959] hover:text-[#C7511F] hover:underline pt-1 border-t border-[#E7E7E7] w-full"
                >
                  退出登录
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- 订单 & 个人中心快捷入口 -->
        <router-link
          to="/orders"
          class="amz-nav-item hidden lg:block px-2 py-1 leading-tight shrink-0"
        >
          <div class="text-[11px] text-[#CCCCCC]">退换与</div>
          <div class="text-[13px] font-bold text-white">我的订单</div>
        </router-link>

        <!-- 心愿 & 足迹 -->
        <router-link
          to="/wishlist"
          class="amz-nav-item hidden sm:block px-2 py-1 leading-tight shrink-0"
        >
          <div class="text-[11px] text-[#CCCCCC]">心愿单</div>
          <div class="text-[13px] font-bold text-white">& 足迹 ({{ currentUser ? currentUser.interaction_count : 0 }})</div>
        </router-link>

        <!-- 购物车图标 + 橙色角标 -->
        <router-link
          to="/cart"
          class="amz-nav-item px-2 py-1 flex items-end gap-1 shrink-0 relative"
        >
          <div class="relative">
            <span class="absolute -top-1.5 left-1/2 -translate-x-1/2 text-[15px] font-bold text-[#FF9900] leading-none">
              {{ cartCount }}
            </span>
            <svg class="w-9 h-7 text-white mt-1.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 32 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M2 3h4l3.5 13h14l3-9H8" />
              <circle cx="12" cy="21" r="1.8" fill="currentColor" />
              <circle cx="22" cy="21" r="1.8" fill="currentColor" />
            </svg>
          </div>
          <span class="text-[13px] font-bold text-white hidden sm:inline pb-0.5">购物车</span>
        </router-link>
      </div>
    </div>

    <!-- ===================== 第二行次级美妆导航 (#232F3E) ===================== -->
    <nav class="bg-[#232F3E] text-white text-[13px]">
      <div class="max-w-[1500px] mx-auto px-2 sm:px-3 h-[39px] flex items-center gap-1 overflow-x-auto no-scrollbar">
        <button
          type="button"
          @click="drawerOpen = true"
          class="amz-nav-item px-2.5 py-1 flex items-center gap-1 font-bold whitespace-nowrap shrink-0"
        >
          <svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2.4" viewBox="0 0 24 24">
            <path stroke-linecap="round" d="M4 6h16M4 12h16M4 18h16" />
          </svg>
          <span>全部</span>
        </button>

        <router-link
          to="/search?sort=hot"
          class="amz-nav-item px-2.5 py-1 whitespace-nowrap shrink-0"
        >
          美妆热销榜
        </router-link>

        <router-link
          v-for="cat in INTEREST_CATEGORIES"
          :key="'subnav-' + cat"
          :to="`/search?category=${encodeURIComponent(cat)}`"
          class="amz-nav-item px-2.5 py-1 whitespace-nowrap shrink-0"
        >
          {{ cat }}
        </router-link>
      </div>
    </nav>

    <!-- ===================== 演示视角横幅（仅在主动切换到非本人演示账号时出现） ===================== -->
    <div
      v-if="isDemoView"
      class="bg-[#EEF4FA] border-b border-[#B7D0E8] text-[#0F1111] text-xs px-4 py-2"
    >
      <div class="max-w-[1500px] mx-auto flex flex-wrap items-center justify-between gap-2">
        <div>
          🧪 当前处于推荐系统实验室<b>演示视角</b>：<b>{{ currentUser?.username || currentUserId }}</b>
          （{{ currentUser?.interaction_count ?? 0 }} 条历史行为），此视角下操作不会记入您的个人账号。
        </div>
        <div class="flex items-center gap-2 shrink-0">
          <button
            type="button"
            @click="demoUserModalOpen = true"
            class="text-[#007185] hover:text-[#C7511F] hover:underline font-medium"
          >
            切换其他演示用户
          </button>
          <button
            type="button"
            @click="backToMyAccount"
            class="px-2.5 py-0.5 rounded bg-[#232F3E] text-white hover:bg-[#131921] font-medium"
          >
            回到我的账号 ({{ authUser?.username }})
          </button>
        </div>
      </div>
    </div>
  </header>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiSuggest } from '../api/client'
import {
  authUser,
  backToMyAccount,
  cartCount,
  CATEGORY_EMOJI,
  clearSearchHistory,
  currentUser,
  currentUserId,
  deliveryLocation,
  demoUserModalOpen,
  drawerOpen,
  fmtPrice,
  INTEREST_CATEGORIES,
  isColdStartAccount,
  isDemoView,
  locationModalOpen,
  logout,
  onImgError,
  openLab,
  prefModalOpen,
  primaryTitle,
  recordSearchHistory,
  removeSearchHistoryItem,
  resetAccountInteractions,
  searchHistory,
  setTitleLang,
  titleLang,
} from '../stores/appStore'

const route = useRoute()
const router = useRouter()

const searchQuery = ref('')
const searchCategory = ref('')
const accountMenuOpen = ref(false)
const dropdownOpen = ref(false)
const suggestLoading = ref(false)
const suggestData = ref(null)
let suggestTimer = null
let suggestSeq = 0

const showDropdown = computed(() => {
  if (!dropdownOpen.value) return false
  if (searchQuery.value) return true
  return searchHistory.value.length > 0
})

watch(
  () => route.query,
  (q) => {
    if (route.name === 'search') {
      searchQuery.value = typeof q.q === 'string' ? q.q : ''
      searchCategory.value = typeof q.category === 'string' ? q.category : ''
    }
  },
  { immediate: true }
)

function onSearchFocus() {
  accountMenuOpen.value = false
  dropdownOpen.value = true
  if (searchQuery.value && !suggestData.value) {
    scheduleSuggest()
  }
}

function onSearchInput() {
  dropdownOpen.value = true
  scheduleSuggest()
}

function scheduleSuggest() {
  if (suggestTimer) {
    clearTimeout(suggestTimer)
    suggestTimer = null
  }
  const q = searchQuery.value.trim()
  if (!q) {
    suggestData.value = null
    suggestLoading.value = false
    return
  }
  suggestLoading.value = true
  const seq = ++suggestSeq
  suggestTimer = setTimeout(async () => {
    try {
      const res = await apiSuggest(q, 8)
      if (seq !== suggestSeq) return
      suggestData.value = res
    } catch {
      if (seq === suggestSeq) suggestData.value = null
    } finally {
      if (seq === suggestSeq) suggestLoading.value = false
    }
  }, 200)
}

function clearSearchInput() {
  searchQuery.value = ''
  suggestData.value = null
  suggestLoading.value = false
  dropdownOpen.value = searchHistory.value.length > 0
}

function submitSearch() {
  const q = searchQuery.value.trim()
  if (q) recordSearchHistory(q)
  dropdownOpen.value = false
  const query = {}
  if (q) query.q = q
  if (searchCategory.value) query.category = searchCategory.value
  router.push({ path: '/search', query })
}

function pickHistoryTerm(term) {
  searchQuery.value = term
  submitSearch()
}

function pickBrand(brand) {
  dropdownOpen.value = false
  router.push({ path: '/search', query: { brand } })
}

function pickCategory(cat) {
  dropdownOpen.value = false
  router.push({ path: '/search', query: { category: cat } })
}

function pickTag(tag) {
  dropdownOpen.value = false
  router.push({ path: '/search', query: { tag } })
}

function pickProduct(itemId) {
  dropdownOpen.value = false
  if (searchQuery.value.trim()) recordSearchHistory(searchQuery.value.trim())
  router.push(`/product/${itemId}`)
}

function closeMenus() {
  accountMenuOpen.value = false
  dropdownOpen.value = false
}

onMounted(() => {
  window.addEventListener('click', closeMenus)
})

onBeforeUnmount(() => {
  window.removeEventListener('click', closeMenus)
  if (suggestTimer) clearTimeout(suggestTimer)
})
</script>
