<template>
  <footer class="mt-8 text-white">
    <!-- Back to top (#37475A) -->
    <button
      type="button"
      @click="scrollToTop"
      class="w-full py-3.5 bg-[#37475A] hover:bg-[#485769] text-center text-[13px] font-medium transition-colors"
    >
      回到顶部
    </button>

    <!-- 四列导航 (#232F3E) -->
    <div class="bg-[#232F3E] border-b border-[#3A4553]">
      <div class="max-w-[1060px] mx-auto px-6 py-10 grid grid-cols-2 md:grid-cols-4 gap-8 text-[13px]">
        <div>
          <h4 class="font-bold text-[15px] mb-3">了解智选美妆</h4>
          <ul class="space-y-2 text-[#DDDDDD]">
            <li><router-link to="/search?sort=hot" class="hover:underline">美妆热销风云榜</router-link></li>
            <li><router-link to="/search?category=%E6%8A%A4%E8%82%A4" class="hover:underline">精选护肤中心</router-link></li>
            <li><router-link to="/search?category=%E5%BD%A9%E5%A6%86" class="hover:underline">人气彩妆专馆</router-link></li>
            <li><router-link to="/search?category=%E9%A6%99%E6%B0%B4%E9%A6%99%E6%B0%9B" class="hover:underline">沙龙香氛系列</router-link></li>
          </ul>
        </div>
        <div>
          <h4 class="font-bold text-[15px] mb-3">个性化推荐技术</h4>
          <ul class="space-y-2 text-[#DDDDDD]">
            <li><button type="button" @click="openLab('data')" class="hover:underline">数据全景分析看板</button></li>
            <li><button type="button" @click="openLab('eval')" class="hover:underline">离线 LLOO 消融实验</button></li>
            <li><button type="button" @click="demoUserModalOpen = true" class="hover:underline">多稀疏度用户视角</button></li>
            <li class="text-[#999999]">Item-CF + TF-IDF 混合引擎</li>
          </ul>
        </div>
        <div>
          <h4 class="font-bold text-[15px] mb-3">会员与购物体验</h4>
          <ul class="space-y-2 text-[#DDDDDD]">
            <li><router-link to="/auth/register" class="hover:underline">注册会员并定制美妆偏好</router-link></li>
            <li><router-link to="/wishlist" class="hover:underline">我的心愿单与评分足迹</router-link></li>
            <li><router-link to="/cart" class="hover:underline">查看购物车与模拟结算</router-link></li>
          </ul>
        </div>
        <div>
          <h4 class="font-bold text-[15px] mb-3">语言与浏览偏好</h4>
          <ul class="space-y-2 text-[#DDDDDD]">
            <li><button type="button" @click="setTitleLang('zh')" class="hover:underline">中文标题优先</button></li>
            <li><button type="button" @click="setTitleLang('bi')" class="hover:underline">中英双语对照</button></li>
            <li><button type="button" @click="setTitleLang('en')" class="hover:underline">English Original</button></li>
          </ul>
        </div>
      </div>
    </div>

    <!-- 底部 Logo + 版权 (#131921) -->
    <div class="bg-[#131921] py-7 px-4 text-center text-xs text-[#CCCCCC]">
      <div class="flex flex-wrap items-center justify-center gap-6 mb-3">
        <router-link to="/" class="inline-flex flex-col items-center">
          <div class="flex items-baseline gap-0.5">
            <span class="text-[17px] font-bold text-white">智选美妆</span>
            <span class="text-[11px] font-bold text-[#FF9900]">.beauty</span>
          </div>
          <svg class="w-16 h-2.5 -mt-0.5" viewBox="0 0 100 16" fill="none">
            <path d="M8 4 Q48 15 88 4" stroke="#FF9900" stroke-width="2.6" stroke-linecap="round" />
          </svg>
        </router-link>
        <div class="flex items-center gap-2 border border-[#848688] rounded-[3px] px-3 py-1 text-xs">
          <span>🌐 展示语言：</span>
          <select
            :value="titleLang"
            @change="setTitleLang($event.target.value)"
            class="bg-[#131921] text-white outline-none cursor-pointer"
          >
            <option value="zh">简体中文</option>
            <option value="bi">中英双语</option>
            <option value="en">English</option>
          </select>
        </div>
      </div>
      <div class="text-[#999999]">
        智选电商 · 智选美妆个性化推荐系统（Amazon All_Beauty 106,293 件精选美妆商品数据驱动）
      </div>
    </div>
  </footer>
</template>

<script setup>
import { demoUserModalOpen, openLab, setTitleLang, titleLang } from '../stores/appStore'

function scrollToTop() {
  window.scrollTo({ top: 0, behavior: 'smooth' })
}
</script>
