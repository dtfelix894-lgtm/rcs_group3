<template>
  <transition name="fade">
    <div
      v-if="prefModalOpen"
      role="dialog"
      aria-modal="true"
      aria-label="我的美妆兴趣偏好"
      class="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4"
    >
      <div class="bg-white rounded-[4px] border border-[#D5D9D9] shadow-2xl w-full max-w-md p-6 relative">
        <button
          type="button"
          @click="prefModalOpen = false"
          class="absolute top-3.5 right-3.5 w-8 h-8 rounded-full hover:bg-[#F0F2F2] text-[#565959]"
        >
          ✕
        </button>

        <h3 class="text-lg font-bold text-[#0F1111]">我的美妆兴趣偏好</h3>
        <p class="text-xs text-[#565959] mt-1">
          最多选择 3 个美妆子分类（已选 {{ draft.length }} / 3），用于冷启动精选与推荐补充
        </p>

        <div class="flex flex-wrap gap-2 mt-4">
          <button
            v-for="cat in INTEREST_CATEGORIES"
            :key="'pm-' + cat"
            type="button"
            @click="toggle(cat)"
            :disabled="!draft.includes(cat) && draft.length >= 3"
            class="px-3 py-1.5 rounded-full text-xs font-medium border transition disabled:opacity-40 disabled:cursor-not-allowed"
            :class="
              draft.includes(cat)
                ? 'bg-[#232F3E] text-white border-[#232F3E]'
                : 'bg-[#F7F7F7] text-[#0F1111] border-[#D5D9D9] hover:border-[#FF9900]'
            "
          >
            {{ CATEGORY_EMOJI[cat] }} {{ cat }}
          </button>
        </div>

        <div class="mt-6 flex items-center justify-end gap-2">
          <button
            type="button"
            @click="draft = []"
            class="px-3.5 py-1.5 rounded-[7px] bg-[#F0F2F2] hover:bg-[#E3E6E6] text-[#0F1111] text-xs font-medium mr-auto"
          >
            清空偏好
          </button>
          <button
            type="button"
            @click="prefModalOpen = false"
            class="px-4 py-1.5 rounded-[7px] border border-[#D5D9D9] bg-white hover:bg-[#F7F7F7] text-xs font-medium"
          >
            取消
          </button>
          <button
            type="button"
            @click="save"
            :disabled="saving"
            class="amz-btn-yellow px-5 py-1.5 rounded-[7px] text-xs font-medium disabled:opacity-60"
          >
            {{ saving ? '保存中…' : '保存并刷新推荐' }}
          </button>
        </div>
      </div>
    </div>
  </transition>
</template>

<script setup>
import { ref, watch } from 'vue'
import { api } from '../api/client'
import {
  authUser,
  CATEGORY_EMOJI,
  clearSession,
  INTEREST_CATEGORIES,
  isMyAccount,
  loadRecommend,
  prefModalOpen,
  toast,
  upsertAuthUserInList,
} from '../stores/appStore'

const draft = ref([])
const saving = ref(false)

watch(prefModalOpen, (open) => {
  if (open && authUser.value) {
    draft.value = [...(authUser.value.preferred_categories || [])]
  }
})

function toggle(cat) {
  const idx = draft.value.indexOf(cat)
  if (idx >= 0) {
    draft.value.splice(idx, 1)
  } else if (draft.value.length < 3) {
    draft.value.push(cat)
  }
}

async function save() {
  if (saving.value) return
  saving.value = true
  try {
    const updated = await api('/api/auth/preferences', {
      method: 'PUT',
      body: JSON.stringify({ preferred_categories: draft.value }),
    })
    authUser.value = updated
    upsertAuthUserInList(updated)
    prefModalOpen.value = false
    if (isMyAccount.value) loadRecommend()
    toast('美妆兴趣偏好已更新，推荐已刷新')
  } catch (e) {
    if (e.status === 401) {
      clearSession()
      prefModalOpen.value = false
    }
    toast('保存偏好失败：' + e.message, 'error')
  } finally {
    saving.value = false
  }
}
</script>
