<template>
  <transition name="fade">
    <div
      v-if="demoUserModalOpen"
      class="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4 overflow-y-auto"
      @click.self="demoUserModalOpen = false"
    >
      <div class="bg-white rounded-[4px] border border-[#D5D9D9] shadow-2xl w-full max-w-2xl p-5 md:p-6 relative">
        <button
          type="button"
          @click="demoUserModalOpen = false"
          class="absolute top-4 right-4 w-8 h-8 rounded-full hover:bg-[#F0F2F2] text-[#565959]"
        >
          ✕
        </button>

        <h3 class="text-lg font-bold text-[#0F1111]">推荐系统实验室 · 全库 412,268 名用户探索器</h3>
        <p class="text-xs text-[#565959] mt-1">
          支持按活跃度分层随机抽样或检索真实用户，对比不同历史稀疏度下的推荐结果（退出后可一键切回个人账号）
        </p>

        <!-- 当前视角提示 + 一键切回 -->
        <div class="mt-3 p-3 rounded-[4px] bg-[#F7F7F7] border border-[#D5D9D9] flex flex-wrap items-center justify-between gap-2 text-xs">
          <div>
            当前视角：<b class="text-[#0F1111]">{{ currentUser?.username || currentUserId }}</b>
            <span class="text-[#565959] ml-1">({{ currentUser?.interaction_count ?? 0 }} 条行为)</span>
          </div>
          <div class="flex items-center gap-2">
            <button
              v-if="isDemoView"
              type="button"
              @click="backToMyAccount(); demoUserModalOpen = false"
              class="px-2.5 py-1 rounded bg-[#232F3E] text-white font-medium"
            >
              回到本人账号
            </button>
            <button
              v-if="isColdStartAccount && currentUser && currentUser.interaction_count > 0"
              type="button"
              @click="resetAccountInteractions('cold_start_user')"
              class="px-2.5 py-1 rounded bg-[#FFF5EE] text-[#C7511F] border border-[#FAD8C4] font-medium"
            >
              重置冷启动账号
            </button>
          </div>
        </div>

        <!-- 快速分层抽样 -->
        <div class="mt-3 p-3.5 rounded-[4px] bg-[#F0F8FF] border border-[#CFE7F0]">
          <div class="text-xs font-bold text-[#0F1111] mb-2">按历史行为稀疏度随机抽取真实用户：</div>
          <div class="flex flex-wrap gap-2">
            <button
              type="button"
              @click="pickAndClose('high')"
              class="px-3 py-1 rounded-[7px] bg-[#C7511F] hover:bg-[#A64218] text-white text-xs font-medium"
            >
              高活跃用户 (≥30条)
            </button>
            <button
              type="button"
              @click="pickAndClose('medium')"
              class="px-3 py-1 rounded-[7px] bg-[#007185] hover:bg-[#005A6A] text-white text-xs font-medium"
            >
              中活跃用户 (8~29条)
            </button>
            <button
              type="button"
              @click="pickAndClose('low')"
              class="px-3 py-1 rounded-[7px] bg-[#067D62] hover:bg-[#05634D] text-white text-xs font-medium"
            >
              长尾低活用户 (2~7条)
            </button>
            <button
              type="button"
              @click="pickAndClose('any')"
              class="px-3 py-1 rounded-[7px] bg-[#232F3E] hover:bg-[#131921] text-white text-xs font-medium"
            >
              全库完全随机
            </button>
          </div>
        </div>

        <!-- 16 分层样本快选 -->
        <div class="mt-3">
          <label class="block text-xs font-bold text-[#0F1111] mb-1">或从 16 个分层代表账号中快速选择：</label>
          <select
            :value="currentUserId"
            @change="onSelectSample($event.target.value)"
            class="w-full px-3 py-2 rounded-[4px] border border-[#D5D9D9] bg-white text-xs md:text-sm outline-none focus:border-[#007185]"
          >
            <optgroup v-for="grp in groupedUsers" :key="grp.label" :label="grp.label">
              <option v-for="u in grp.items" :key="u.user_id" :value="u.user_id">
                {{ u.is_cold_start_account ? '🌱 ' : (u.is_registered ? '🙋 ' : '👤 ') }}{{ u.username }} ({{ u.interaction_count }}条)
              </option>
            </optgroup>
          </select>
        </div>

        <!-- 搜索框 -->
        <form class="mt-3 flex gap-2" @submit.prevent="loadBrowse(true)">
          <input
            v-model.trim="searchQ"
            type="text"
            placeholder="输入用户昵称或 user_id 片段（如 User_AE2、User_AF…）"
            class="flex-1 px-3 py-1.5 rounded-[4px] border border-[#D5D9D9] text-sm outline-none focus:border-[#007185]"
          />
          <button
            type="submit"
            :disabled="loading"
            class="amz-btn-yellow px-4 py-1.5 rounded-[7px] text-xs font-medium"
          >
            {{ loading ? '检索中…' : '搜索用户' }}
          </button>
        </form>

        <div class="mt-2.5 flex items-center justify-between text-xs text-[#565959]">
          <span>已加载 <b class="text-[#0F1111]">{{ browseList.length }}</b> / {{ browseTotal.toLocaleString() }} 名可浏览用户</span>
          <span v-if="searchQ">关键词：「{{ searchQ }}」</span>
        </div>

        <div
          class="mt-2 max-h-64 overflow-y-auto divide-y divide-[#E7E7E7] border border-[#D5D9D9] rounded-[4px]"
          @scroll.passive="onScroll"
        >
          <div v-if="!browseList.length && !loading" class="px-4 py-8 text-center text-[#565959] text-xs">
            输入关键词搜索，或直接向下滚动浏览全库高活跃用户
          </div>
          <div
            v-for="u in browseList"
            :key="'du-' + u.user_id"
            @click="selectUserObject(u); demoUserModalOpen = false"
            class="px-4 py-2.5 flex items-center justify-between hover:bg-[#F7F7F7] cursor-pointer"
          >
            <div>
              <div class="text-sm font-medium text-[#0F1111]">
                {{ u.is_cold_start_account ? '🌱 ' : '👤 ' }}{{ u.username }}
                <span class="text-xs text-[#565959] font-mono ml-1">({{ u.user_id }})</span>
              </div>
              <div class="text-xs text-[#565959]">{{ u.group || '真实用户' }}</div>
            </div>
            <div class="flex items-center gap-2 shrink-0">
              <span class="px-2 py-0.5 rounded bg-[#F0F2F2] text-xs font-medium text-[#0F1111]">
                {{ u.interaction_count }} 条
              </span>
              <span class="text-xs text-[#007185] font-medium">切换 ›</span>
            </div>
          </div>
          <div v-if="loading" class="px-4 py-3 text-center text-xs text-[#565959]">加载中…</div>
          <div v-else-if="hasMore && browseList.length" class="px-4 py-2.5 text-center text-xs text-[#565959]">
            继续向下滚动加载更多
          </div>
        </div>
      </div>
    </div>
  </transition>
</template>

<script setup>
import { ref, watch } from 'vue'
import { api } from '../api/client'
import {
  backToMyAccount,
  currentUser,
  currentUserId,
  demoUserModalOpen,
  groupedUsers,
  isColdStartAccount,
  isDemoView,
  onUserChange,
  pickRandomUser,
  resetAccountInteractions,
  selectUserObject,
  toast,
  users,
} from '../stores/appStore'

const searchQ = ref('')
const loading = ref(false)
const browseList = ref([])
const browseTotal = ref(0)
const hasMore = ref(false)
const PAGE_SIZE = 40

watch(demoUserModalOpen, (open) => {
  if (open && !browseList.value.length) {
    browseList.value = [...users.value]
    loadBrowse(true)
  }
})

async function loadBrowse(reset = false) {
  if (loading.value) return
  if (!reset && !hasMore.value && browseList.value.length) return
  loading.value = true
  const offset = reset ? 0 : browseList.value.length
  try {
    const params = new URLSearchParams({ offset: String(offset), limit: String(PAGE_SIZE) })
    if (searchQ.value) params.set('q', searchQ.value)
    const data = await api(`/api/users/browse?${params}`)
    browseTotal.value = data.total ?? 0
    hasMore.value = !!data.has_more
    if (reset) {
      browseList.value = data.items || []
    } else {
      const seen = new Set(browseList.value.map((u) => u.user_id))
      for (const u of data.items || []) {
        if (!seen.has(u.user_id)) browseList.value.push(u)
      }
    }
  } catch (e) {
    toast('用户列表加载失败：' + e.message, 'error')
  } finally {
    loading.value = false
  }
}

function onScroll(e) {
  const el = e.target
  if (el.scrollTop + el.clientHeight >= el.scrollHeight - 48) {
    loadBrowse(false)
  }
}

function onSelectSample(uid) {
  currentUserId.value = uid
  onUserChange()
  demoUserModalOpen.value = false
}

async function pickAndClose(tier) {
  demoUserModalOpen.value = false
  await pickRandomUser(tier)
}
</script>
