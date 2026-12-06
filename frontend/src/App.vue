<template>
  <div class="min-h-screen flex flex-col">
    <!-- 底层页面容器：当任意弹窗/抽屉打开时原生 inert 冻结交互与焦点 -->
    <div
      :inert="hasBlockingModal"
      :aria-hidden="hasBlockingModal ? 'true' : undefined"
      class="min-h-screen flex flex-col"
      :class="!route.meta.minimalChrome ? 'pb-14 md:pb-0' : ''"
    >
      <AmazonHeader v-if="!route.meta.minimalChrome" />

      <main class="flex-1">
        <router-view v-slot="{ Component }">
          <KeepAlive :include="['HomeView', 'SearchView']">
            <component :is="Component" />
          </KeepAlive>
        </router-view>
      </main>

      <AmazonFooter v-if="!route.meta.minimalChrome" />

      <!-- 悬浮商品横向对比栏 -->
      <transition name="fade">
        <div
          v-if="!route.meta.minimalChrome && compareIds.length > 0"
          class="fixed bottom-16 md:bottom-5 right-3 sm:right-5 z-30 bg-[#232F3E] text-white rounded-lg shadow-xl border border-[#37475A] px-3.5 py-2.5 flex items-center gap-3 text-xs"
        >
          <div class="flex items-center gap-1.5">
            <span class="text-base">⚖️</span>
            <div>
              <div class="font-bold">已选对比 {{ compareIds.length }} / 4</div>
              <div class="text-[10px] text-[#CCCCCC]">
                {{ compareIds.length < 2 ? '再选 1 件即可横向对比' : '点击立即对比详情参数' }}
              </div>
            </div>
          </div>
          <button
            type="button"
            @click="openCompareDrawer"
            :disabled="compareIds.length < 2"
            class="amz-btn-yellow px-3 py-1 rounded-full text-xs font-semibold disabled:opacity-50 disabled:cursor-not-allowed"
          >
            开始对比
          </button>
          <button
            type="button"
            @click="clearCompare"
            class="text-[#CCCCCC] hover:text-white text-xs px-1"
            title="清空对比列表"
          >
            清空
          </button>
        </div>
      </transition>

      <!-- 移动端底部固定导航栏 -->
      <MobileBottomNav v-if="!route.meta.minimalChrome" />
    </div>

    <!-- 全局抽屉与弹窗（位于 inert 容器之外 / Teleport 至 body） -->
    <SideDrawer />
    <LocationModal />
    <PrefModal />
    <DemoUserModal />
    <AsyncLabDashboardModal v-if="labLoaded" />
    <CompareDrawer />

    <!-- 全局 Toast（支持交互式撤销按钮） -->
    <div class="fixed top-20 right-4 z-[70] space-y-2 pointer-events-none">
      <transition-group name="toast">
        <div
          v-for="t in toasts"
          :key="t.id"
          class="px-4 py-2.5 rounded-[4px] shadow-lg text-xs sm:text-sm max-w-sm border pointer-events-auto flex items-center justify-between gap-3"
          :class="
            t.type === 'error'
              ? 'bg-[#C40000] text-white border-[#990000]'
              : 'bg-[#232F3E] text-white border-[#131921]'
          "
        >
          <span>{{ t.msg }}</span>
          <button
            v-if="t.action"
            type="button"
            @click="() => { t.action.onClick?.(); dismissToast(t.id) }"
            class="px-2 py-0.5 rounded bg-[#FFD814] text-[#0F1111] font-semibold text-xs hover:bg-[#F7CA00] shrink-0"
          >
            {{ t.action.label }}
          </button>
        </div>
      </transition-group>
    </div>
  </div>
</template>

<script setup>
import { defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import AmazonFooter from './components/AmazonFooter.vue'
import AmazonHeader from './components/AmazonHeader.vue'
import CompareDrawer from './components/CompareDrawer.vue'
import DemoUserModal from './components/DemoUserModal.vue'
import LocationModal from './components/LocationModal.vue'
import MobileBottomNav from './components/MobileBottomNav.vue'
import PrefModal from './components/PrefModal.vue'
import SideDrawer from './components/SideDrawer.vue'

const AsyncLabDashboardModal = defineAsyncComponent(() =>
  import('./components/LabDashboardModal.vue')
)
const labLoaded = ref(false)
watch(
  () => labModalOpen.value,
  (open) => {
    if (open) labLoaded.value = true
  },
  { immediate: true }
)
import {
  clearCompare,
  compareDrawerOpen,
  compareIds,
  demoUserModalOpen,
  dismissToast,
  drawerOpen,
  hasBlockingModal,
  initApp,
  labModalOpen,
  locationModalOpen,
  openCompareDrawer,
  prefModalOpen,
  toasts,
} from './stores/appStore'

const route = useRoute()
let savedScrollY = 0
let isScrollLocked = false

function lockBodyScroll(locked) {
  const docEl = document.documentElement
  const body = document.body
  if (locked) {
    if (isScrollLocked) return
    savedScrollY = window.scrollY || window.pageYOffset || 0
    const scrollbarWidth = Math.max(0, window.innerWidth - docEl.clientWidth)
    docEl.style.overflow = 'hidden'
    body.style.position = 'fixed'
    body.style.top = `-${savedScrollY}px`
    body.style.left = '0'
    body.style.right = '0'
    body.style.width = '100%'
    body.style.overflow = 'hidden'
    body.style.paddingRight = scrollbarWidth ? `${scrollbarWidth}px` : ''
    isScrollLocked = true
  } else {
    if (!isScrollLocked) return
    docEl.style.overflow = ''
    body.style.position = ''
    body.style.top = ''
    body.style.left = ''
    body.style.right = ''
    body.style.width = ''
    body.style.overflow = ''
    body.style.paddingRight = ''
    isScrollLocked = false
    window.scrollTo(0, savedScrollY)
  }
}

watch(hasBlockingModal, (locked) => {
  lockBodyScroll(locked)
})

function onKeydown(e) {
  if (e.key === 'Escape') {
    drawerOpen.value = false
    locationModalOpen.value = false
    prefModalOpen.value = false
    demoUserModalOpen.value = false
    labModalOpen.value = false
    compareDrawerOpen.value = false
  }
}

onMounted(() => {
  initApp()
  window.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  lockBodyScroll(false)
  window.removeEventListener('keydown', onKeydown)
})
</script>
