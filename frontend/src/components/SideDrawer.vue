<template>
  <transition name="fade">
    <div
      v-if="drawerOpen"
      class="fixed inset-0 z-50 bg-black/65"
      @click="drawerOpen = false"
    />
  </transition>

  <transition name="drawer">
    <aside
      v-if="drawerOpen"
      class="fixed top-0 left-0 z-50 h-full w-[320px] sm:w-[360px] bg-white shadow-2xl flex flex-col"
    >
      <!-- 顶部深色欢迎条 (#232F3E) -->
      <div class="bg-[#232F3E] text-white px-5 py-3.5 flex items-center justify-between shrink-0">
        <div class="flex items-center gap-2.5 min-w-0">
          <div class="w-7 h-7 rounded-full bg-white text-[#232F3E] flex items-center justify-center font-bold text-sm shrink-0">
            {{ authUser ? (authUser.username || 'U').slice(0, 1).toUpperCase() : '👤' }}
          </div>
          <router-link
            v-if="!authUser"
            to="/auth/login"
            @click="drawerOpen = false"
            class="text-[17px] font-bold hover:underline truncate"
          >
            您好，请登录
          </router-link>
          <span v-else class="text-[17px] font-bold truncate">
            您好，{{ authUser.username }}
          </span>
        </div>
        <button
          type="button"
          @click="drawerOpen = false"
          class="text-white/80 hover:text-white text-xl px-1"
          aria-label="关闭菜单"
        >
          ✕
        </button>
      </div>

      <!-- 抽屉内容区 -->
      <div class="flex-1 overflow-y-auto divide-y divide-[#D5D9D9] text-[14px] text-[#0F1111]">
        <!-- 热门趋势 -->
        <div class="py-3">
          <div class="px-6 py-1.5 text-[16px] font-bold">美妆趋势</div>
          <router-link
            to="/search?sort=hot"
            @click="drawerOpen = false"
            class="block px-6 py-2.5 hover:bg-[#EAEDED]"
          >
            美妆热销风云榜 (Best Sellers)
          </router-link>
          <router-link
            to="/search?sort=rating"
            @click="drawerOpen = false"
            class="block px-6 py-2.5 hover:bg-[#EAEDED]"
          >
            高分口碑美妆精选
          </router-link>
          <router-link
            to="/search?sort=reviews"
            @click="drawerOpen = false"
            class="block px-6 py-2.5 hover:bg-[#EAEDED]"
          >
            最多好评热议商品
          </router-link>
        </div>

        <!-- 按美妆品类选购 -->
        <div class="py-3">
          <div class="px-6 py-1.5 text-[16px] font-bold">按美妆品类选购</div>
          <router-link
            v-for="cat in INTEREST_CATEGORIES"
            :key="'dr-' + cat"
            :to="`/search?category=${encodeURIComponent(cat)}`"
            @click="drawerOpen = false"
            class="flex items-center justify-between px-6 py-2.5 hover:bg-[#EAEDED]"
          >
            <span>{{ CATEGORY_EMOJI[cat] }} {{ cat }}</span>
            <span class="text-[#565959] text-xs">›</span>
          </router-link>
        </div>

        <!-- 个人中心 -->
        <div class="py-3">
          <div class="px-6 py-1.5 text-[16px] font-bold">帮助与设置</div>
          <router-link
            to="/orders"
            @click="drawerOpen = false"
            class="block px-6 py-2.5 hover:bg-[#EAEDED]"
          >
            我的订单记录
          </router-link>
          <router-link
            to="/account"
            @click="drawerOpen = false"
            class="block px-6 py-2.5 hover:bg-[#EAEDED]"
          >
            个人中心与地址簿
          </router-link>
          <router-link
            to="/wishlist"
            @click="drawerOpen = false"
            class="block px-6 py-2.5 hover:bg-[#EAEDED]"
          >
            我的心愿单与评分足迹
          </router-link>
          <router-link
            to="/cart"
            @click="drawerOpen = false"
            class="block px-6 py-2.5 hover:bg-[#EAEDED]"
          >
            我的购物车
          </router-link>
          <button
            v-if="authUser"
            type="button"
            @click="drawerOpen = false; prefModalOpen = true"
            class="w-full text-left px-6 py-2.5 hover:bg-[#EAEDED]"
          >
            美妆兴趣偏好设置
          </button>
          <router-link
            v-if="!authUser"
            to="/auth/login"
            @click="drawerOpen = false"
            class="block px-6 py-2.5 hover:bg-[#EAEDED] text-[#007185] font-medium"
          >
            登录 / 注册账号
          </router-link>
          <button
            v-else
            type="button"
            @click="drawerOpen = false; logout()"
            class="w-full text-left px-6 py-2.5 hover:bg-[#EAEDED] text-[#C7511F]"
          >
            退出登录
          </button>
        </div>

        <!-- 推荐系统实验室（收纳二级入口） -->
        <div class="py-3 bg-[#F7F7F7]">
          <div class="px-6 py-1.5 text-[13px] font-bold text-[#565959]">推荐系统实验室（答辩/分析工具）</div>
          <button
            type="button"
            @click="drawerOpen = false; openLab('data')"
            class="w-full text-left px-6 py-2.5 hover:bg-[#EAEDED] flex items-center justify-between"
          >
            <span>📊 数据全景与算法离线评测</span>
            <span class="text-xs text-[#007185]">打开</span>
          </button>
          <button
            type="button"
            @click="drawerOpen = false; demoUserModalOpen = true"
            class="w-full text-left px-6 py-2.5 hover:bg-[#EAEDED] flex items-center justify-between"
          >
            <span>👥 41.2 万真实用户演示探索器</span>
            <span class="text-xs text-[#007185]">切换</span>
          </button>
        </div>
      </div>
    </aside>
  </transition>
</template>

<script setup>
import {
  authUser,
  CATEGORY_EMOJI,
  demoUserModalOpen,
  drawerOpen,
  INTEREST_CATEGORIES,
  logout,
  openLab,
  prefModalOpen,
} from '../stores/appStore'
</script>
