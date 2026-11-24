<template>
  <nav
    aria-label="移动端底部导航"
    class="md:hidden fixed bottom-0 inset-x-0 z-40 bg-white border-t border-[#D5D9D9] shadow-[0_-2px_10px_rgba(0,0,0,0.06)] flex items-stretch justify-around h-14 select-none"
  >
    <router-link
      to="/"
      class="flex-1 flex flex-col items-center justify-center gap-0.5 text-[11px]"
      :class="route.path === '/' ? 'text-[#C7511F] font-bold' : 'text-[#565959]'"
    >
      <svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" d="M3 10.5L12 3l9 7.5V20a1 1 0 01-1 1h-5v-6H9v6H4a1 1 0 01-1-1v-9.5z" />
      </svg>
      <span>首页</span>
    </router-link>

    <button
      type="button"
      @click="drawerOpen = true"
      class="flex-1 flex flex-col items-center justify-center gap-0.5 text-[11px]"
      :class="route.path === '/search' ? 'text-[#C7511F] font-bold' : 'text-[#565959]'"
    >
      <svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" d="M4 6h7v7H4V6zm9 0h7v7h-7V6zM4 15h7v5H4v-5zm9 0h7v5h-7v-5z" />
      </svg>
      <span>分类</span>
    </button>

    <router-link
      to="/cart"
      class="flex-1 flex flex-col items-center justify-center gap-0.5 text-[11px] relative"
      :class="route.path === '/cart' ? 'text-[#C7511F] font-bold' : 'text-[#565959]'"
    >
      <div class="relative">
        <svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M3 4h2l2.4 10h11.2l2-7H6.5" />
          <circle cx="9.5" cy="18.5" r="1.4" fill="currentColor" />
          <circle cx="17.5" cy="18.5" r="1.4" fill="currentColor" />
        </svg>
        <span
          v-if="cartCount > 0"
          class="absolute -top-1.5 -right-2.5 min-w-[16px] h-4 px-1 rounded-full bg-[#E47911] text-white text-[10px] font-bold flex items-center justify-center leading-none"
        >
          {{ cartCount > 99 ? '99+' : cartCount }}
        </span>
      </div>
      <span>购物车</span>
    </router-link>

    <router-link
      to="/orders"
      class="flex-1 flex flex-col items-center justify-center gap-0.5 text-[11px]"
      :class="route.path === '/orders' ? 'text-[#C7511F] font-bold' : 'text-[#565959]'"
    >
      <svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" d="M7 4h10a2 2 0 012 2v14l-3-2-2 2-2-2-2 2-3-2V6a2 2 0 012-2zm2 5h6m-6 4h6" />
      </svg>
      <span>订单</span>
    </router-link>

    <router-link
      to="/account"
      class="flex-1 flex flex-col items-center justify-center gap-0.5 text-[11px]"
      :class="route.path === '/account' ? 'text-[#C7511F] font-bold' : 'text-[#565959]'"
    >
      <svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
        <circle cx="12" cy="8" r="4" />
        <path stroke-linecap="round" stroke-linejoin="round" d="M4 20c1.5-3.5 4.5-5 8-5s6.5 1.5 8 5" />
      </svg>
      <span>我的</span>
    </router-link>
  </nav>
</template>

<script setup>
import { useRoute } from 'vue-router'
import { cartCount, drawerOpen } from '../stores/appStore'

const route = useRoute()
</script>
