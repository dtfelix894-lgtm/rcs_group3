<template>
  <div class="max-w-[1200px] mx-auto px-3 sm:px-5 py-6 min-h-[70vh]">
    <div class="bg-white border border-[#E7E7E7] p-5 md:p-6">
      <div class="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-[#E7E7E7]">
        <div>
          <h1 class="text-2xl font-medium text-[#0F1111]">我的订单</h1>
          <p class="text-xs text-[#565959] mt-1">
            查看云端历史订单快照、配送信息与商品明细（下单自动记录为购后正向偏好）
          </p>
        </div>
        <div class="flex items-center gap-2">
          <button
            v-if="authUser"
            type="button"
            @click="loadOrders"
            :disabled="loading"
            class="px-3.5 py-1.5 rounded-[7px] border border-[#D5D9D9] bg-[#F7F7F7] hover:bg-[#EAEDED] text-xs font-medium disabled:opacity-50"
          >
            ↻ 刷新订单
          </button>
          <router-link
            to="/cart"
            class="amz-btn-yellow px-4 py-1.5 rounded-[7px] text-xs font-medium"
          >
            前往购物车
          </router-link>
        </div>
      </div>

      <!-- 未登录引导 -->
      <div v-if="!authUser" class="py-16 text-center">
        <div class="text-4xl mb-3">📦</div>
        <div class="text-lg font-bold text-[#0F1111]">登录后查看您的云端订单记录</div>
        <p class="text-xs text-[#565959] mt-1">
          支持保存多地址快照、下单明细追踪与个性化购后推荐更新
        </p>
        <div class="mt-4 flex items-center justify-center gap-3">
          <router-link to="/auth/login" class="amz-btn-yellow px-5 py-2 rounded-[7px] text-xs font-medium">
            立即登录
          </router-link>
          <router-link
            to="/auth/register"
            class="px-5 py-2 rounded-[7px] border border-[#D5D9D9] bg-white hover:bg-[#F7F7F7] text-xs font-medium"
          >
            注册新账号
          </router-link>
        </div>
      </div>

      <!-- 加载骨架屏 -->
      <div v-else-if="loading && !orders.length" class="space-y-4 mt-5">
        <div v-for="n in 3" :key="'ord-sk-' + n" class="h-36 rounded skeleton" />
      </div>

      <!-- 异常重试 -->
      <div
        v-else-if="errorMsg && !orders.length"
        class="my-10 p-6 text-center border border-[#FAD8C4] bg-[#FFF5EE] rounded"
      >
        <div class="text-sm font-bold text-[#C7511F]">订单列表加载失败</div>
        <p class="text-xs text-[#565959] mt-1">{{ errorMsg }}</p>
        <button
          type="button"
          @click="loadOrders"
          class="amz-btn-yellow mt-3 px-5 py-1.5 rounded-[7px] text-xs font-medium"
        >
          重试加载
        </button>
      </div>

      <!-- 空订单 -->
      <div v-else-if="!orders.length" class="py-16 text-center">
        <div class="text-4xl mb-3">🛍️</div>
        <div class="text-base font-bold text-[#0F1111]">您还没有下单记录</div>
        <p class="text-xs text-[#565959] mt-1">将喜欢的美妆好物加入购物车并提交模拟订单即可在这里查看</p>
        <router-link to="/search?sort=hot" class="amz-btn-yellow inline-block mt-4 px-5 py-1.5 rounded-[7px] text-xs font-medium">
          去逛逛美妆热销榜
        </router-link>
      </div>

      <!-- 订单列表 -->
      <div v-else class="mt-5 space-y-5">
        <article
          v-for="ord in orders"
          :key="ord.order_id"
          class="border border-[#D5D9D9] rounded-[6px] overflow-hidden"
        >
          <!-- 订单头部灰栏 -->
          <div class="bg-[#F0F2F2] border-b border-[#D5D9D9] px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div class="flex flex-wrap items-center gap-5">
              <div>
                <div class="text-[#565959]">下单时间</div>
                <div class="font-medium text-[#0F1111]">{{ fmtTime(ord.created_at) }}</div>
              </div>
              <div>
                <div class="text-[#565959]">订单总额</div>
                <div class="font-bold text-[#B12704]">${{ Number(ord.total_amount || 0).toFixed(2) }}</div>
              </div>
              <div>
                <div class="text-[#565959]">收货人</div>
                <div class="font-medium text-[#0F1111]">
                  {{ ord.address_snapshot?.recipient || '—' }}
                  <span v-if="ord.address_snapshot?.region" class="text-[#565959] font-normal">
                    ({{ ord.address_snapshot.region }})
                  </span>
                </div>
              </div>
            </div>

            <div class="flex items-center gap-3">
              <span class="font-mono text-[#565959]">订单号 #{{ ord.order_id }}</span>
              <span class="px-2.5 py-0.5 rounded-full bg-[#E8F5E9] text-[#067D62] border border-[#C8E6C9] font-semibold">
                {{ ord.status || '已支付' }}
              </span>
            </div>
          </div>

          <!-- 地址快照条 -->
          <div v-if="ord.address_snapshot" class="px-4 py-2 bg-[#FAFAFA] border-b border-[#E7E7E7] text-xs text-[#565959]">
            📍 配送地址：
            <span class="text-[#0F1111]">
              {{ ord.address_snapshot.recipient }}
              <span v-if="ord.address_snapshot.phone">({{ ord.address_snapshot.phone }})</span>
              · {{ ord.address_snapshot.region }} {{ ord.address_snapshot.detail }}
              <span v-if="ord.address_snapshot.zip_code">· 邮编 {{ ord.address_snapshot.zip_code }}</span>
            </span>
          </div>

          <!-- 商品明细 -->
          <div class="divide-y divide-[#E7E7E7] px-4">
            <div
              v-for="(it, idx) in ord.items || []"
              :key="`${ord.order_id}-${it.item_id}-${idx}`"
              class="py-3 flex items-center gap-3.5"
            >
              <router-link
                :to="`/product/${it.item_id}`"
                class="w-16 h-16 bg-[#F7F7F7] p-1.5 rounded shrink-0 flex items-center justify-center"
              >
                <img :src="it.image_url" @error="onImgError" class="max-w-full max-h-full object-contain" />
              </router-link>

              <div class="flex-1 min-w-0">
                <router-link
                  :to="`/product/${it.item_id}`"
                  class="text-[13px] font-medium text-[#007185] hover:text-[#C7511F] hover:underline line-clamp-2"
                >
                  {{ primaryTitle(it) }}
                </router-link>
                <div class="text-xs text-[#565959] mt-0.5">
                  单价 ${{ Number(it.unit_price || 0).toFixed(2) }} × {{ it.qty }} 件
                </div>
              </div>

              <div class="text-right shrink-0 space-y-1">
                <div class="text-sm font-bold text-[#0F1111]">
                  ${{ (Number(it.unit_price || 0) * Number(it.qty || 1)).toFixed(2) }}
                </div>
                <button
                  type="button"
                  @click="buyAgain(it)"
                  class="amz-btn-yellow px-3 py-1 rounded-full text-[11px] font-medium"
                >
                  再次购买
                </button>
              </div>
            </div>
          </div>

          <div class="bg-[#FAFAFA] border-t border-[#E7E7E7] px-4 py-2 text-right text-xs text-[#565959]">
            共 <b class="text-[#0F1111]">{{ ord.item_count }}</b> 件商品 · 实付模拟总额
            <b class="text-[#B12704] text-sm">${{ Number(ord.total_amount || 0).toFixed(2) }}</b>
          </div>
        </article>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import { apiGetOrders } from '../api/client'
import {
  addToCart,
  authUser,
  clearSession,
  fmtTime,
  onImgError,
  primaryTitle,
  toast,
} from '../stores/appStore'

const orders = ref([])
const loading = ref(false)
const errorMsg = ref('')

async function loadOrders() {
  if (!authUser.value) {
    orders.value = []
    return
  }
  loading.value = true
  errorMsg.value = ''
  try {
    const res = await apiGetOrders()
    orders.value = Array.isArray(res) ? res : res.items || []
  } catch (e) {
    errorMsg.value = e.message || '加载失败'
    if (e.status === 401) {
      clearSession()
      toast('登录已过期，请重新登录', 'error')
    }
  } finally {
    loading.value = false
  }
}

function buyAgain(it) {
  addToCart(
    {
      item_id: it.item_id,
      title: it.title,
      title_zh: it.title_zh || it.title,
      image_url: it.image_url,
      price: it.unit_price,
    },
    1
  )
}

watch(
  () => authUser.value?.user_id,
  () => {
    loadOrders()
  },
  { immediate: true }
)
</script>
