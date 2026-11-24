<template>
  <div class="max-w-[1440px] mx-auto px-3 sm:px-5 py-5 min-h-[70vh]">
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      <!-- 左侧：购物车商品清单 -->
      <section class="lg:col-span-9 bg-white p-5 md:p-6 border border-[#E7E7E7]">
        <div class="flex flex-wrap items-baseline justify-between gap-2 pb-3 border-b border-[#DDD]">
          <div>
            <div class="flex items-center gap-2">
              <h1 class="text-2xl font-medium text-[#0F1111]">购物车</h1>
              <span
                v-if="authUser"
                class="px-2 py-0.5 rounded bg-[#E6F4F7] text-[#007185] text-[11px] font-medium"
              >
                ☁️ 已开启云端同步
              </span>
            </div>
            <button
              v-if="cart.length"
              type="button"
              @click="toggleSelectAll(!allSelected)"
              class="text-xs text-[#007185] hover:text-[#C7511F] hover:underline mt-1"
            >
              {{ allSelected ? '取消全选' : '全选所有商品' }}
            </button>
          </div>
          <span class="hidden sm:inline text-xs text-[#565959]">单价</span>
        </div>

        <!-- 空购物车 -->
        <div v-if="!cart.length" class="py-12 flex flex-col sm:flex-row items-center justify-center gap-6">
          <div class="w-28 h-28 rounded-full bg-[#F7F7F7] flex items-center justify-center text-4xl">
            🛒
          </div>
          <div>
            <div class="text-xl font-bold text-[#0F1111]">您的智选美妆购物车是空的</div>
            <p class="text-xs text-[#565959] mt-1">
              逛逛人气护肤、口碑彩妆或「猜你喜欢」精选商品，将心仪好物加入购物车
            </p>
            <div class="mt-4 flex flex-wrap gap-2">
              <router-link
                to="/search?sort=hot"
                class="amz-btn-yellow px-5 py-1.5 rounded-[7px] text-xs font-medium"
              >
                逛逛美妆热销榜
              </router-link>
              <router-link
                v-if="authUser"
                to="/orders"
                class="px-5 py-1.5 rounded-[7px] border border-[#D5D9D9] bg-white hover:bg-[#F7F7F7] text-xs font-medium"
              >
                查看我的订单
              </router-link>
              <router-link
                v-else
                to="/auth/login"
                class="px-5 py-1.5 rounded-[7px] border border-[#D5D9D9] bg-white hover:bg-[#F7F7F7] text-xs font-medium"
              >
                登录您的账户
              </router-link>
            </div>
          </div>
        </div>

        <!-- 商品列表 -->
        <div v-else class="divide-y divide-[#E7E7E7]">
          <div
            v-for="item in cart"
            :key="'ci-' + item.item_id"
            class="py-4 flex gap-3 sm:gap-4 items-start"
          >
            <input
              type="checkbox"
              :checked="item.selected !== false"
              @change="toggleCartItem(item.item_id)"
              class="mt-2 w-4 h-4 accent-[#007185] cursor-pointer shrink-0"
            />
            <router-link
              :to="`/product/${item.item_id}`"
              class="w-24 h-24 sm:w-32 sm:h-32 bg-[#F7F7F7] flex items-center justify-center p-2 shrink-0"
            >
              <img :src="item.image_url" @error="onImgError" class="max-w-full max-h-full object-contain" />
            </router-link>

            <div class="flex-1 min-w-0">
              <router-link
                :to="`/product/${item.item_id}`"
                class="text-[15px] font-medium text-[#0F1111] hover:text-[#C7511F] line-clamp-2 leading-snug"
              >
                {{ primaryTitle(item) }}
              </router-link>
              <div class="text-xs text-[#007600] mt-1">现货有售 · 智选极速达</div>
              <div class="text-xs text-[#565959] mt-0.5 flex items-center gap-2 flex-wrap">
                <span v-if="item.brand" class="font-medium text-[#0F1111]">{{ item.brand }}</span>
                <span>品类：{{ item.sub_category }}</span>
              </div>

              <!-- 数量与操作栏 -->
              <div class="mt-3 flex flex-wrap items-center gap-3 text-xs">
                <div class="inline-flex items-center border border-[#D5D9D9] rounded-[7px] bg-[#F0F2F2] overflow-hidden">
                  <button
                    type="button"
                    @click="item.qty > 1 ? updateCartQty(item.item_id, item.qty - 1) : removeFromCart(item.item_id)"
                    class="px-2.5 py-1 hover:bg-[#E3E6E6] font-bold"
                  >
                    −
                  </button>
                  <span class="px-2.5 py-1 bg-white text-[#0F1111] font-medium">{{ item.qty }}</span>
                  <button
                    type="button"
                    @click="updateCartQty(item.item_id, item.qty + 1)"
                    class="px-2.5 py-1 hover:bg-[#E3E6E6] font-bold"
                  >
                    +
                  </button>
                </div>

                <span class="text-[#DDD]">|</span>
                <button
                  type="button"
                  @click="removeFromCart(item.item_id)"
                  class="text-[#007185] hover:text-[#C7511F] hover:underline"
                >
                  删除
                </button>
                <span class="text-[#DDD]">|</span>
                <button
                  type="button"
                  @click="moveToWishlist(item)"
                  class="text-[#007185] hover:text-[#C7511F] hover:underline"
                >
                  移入心愿单
                </button>
              </div>
            </div>

            <div class="text-right shrink-0">
              <PriceTag :price="item.price" />
            </div>
          </div>

          <div class="pt-4 text-right text-[18px] text-[#0F1111]">
            小计（{{ cartSelectedCount }} 件商品）：
            <b class="font-bold">${{ cartSubtotal.toFixed(2) }}</b>
          </div>
        </div>
      </section>

      <!-- 右侧：收货地址选择 + 结算栏 + 猜你喜欢小推荐 -->
      <aside class="lg:col-span-3 space-y-4">
        <div class="bg-white p-5 border border-[#E7E7E7] space-y-3">
          <!-- 收货地址选择区 -->
          <div class="pb-3 border-b border-[#E7E7E7] space-y-2">
            <div class="flex items-center justify-between text-xs">
              <span class="font-bold text-[#0F1111]">收货地址</span>
              <button
                type="button"
                @click="locationModalOpen = true"
                class="text-[#007185] hover:text-[#C7511F] hover:underline"
              >
                {{ authUser ? '新增 / 切换' : '修改配送地' }}
              </button>
            </div>

            <template v-if="authUser">
              <div v-if="addressesLoading && !cloudAddresses.length" class="h-12 rounded skeleton" />
              <div v-else-if="cloudAddresses.length" class="space-y-1.5">
                <select
                  v-model="selectedAddrId"
                  aria-label="选择收货地址"
                  class="w-full px-2.5 py-2 rounded-[4px] border border-[#D5D9D9] bg-[#F7F7F7] text-xs outline-none focus:border-[#007185]"
                >
                  <option v-for="a in cloudAddresses" :key="'ca-' + a.id" :value="a.id">
                    {{ a.recipient }} · {{ a.region }} {{ a.detail }}
                  </option>
                </select>
                <div v-if="activeAddressObj" class="text-[11px] text-[#565959] bg-[#F7F7F7] p-2 rounded border border-[#E7E7E7] leading-snug">
                  <div class="font-medium text-[#0F1111]">
                    {{ activeAddressObj.recipient }} {{ activeAddressObj.phone }}
                  </div>
                  <div class="mt-0.5">
                    {{ activeAddressObj.region }} {{ activeAddressObj.detail }}
                    <span v-if="activeAddressObj.zip_code">({{ activeAddressObj.zip_code }})</span>
                  </div>
                </div>
              </div>
              <div v-else class="text-xs text-[#565959] bg-[#FEF8F2] border border-[#F5DFC2] rounded p-2.5">
                暂无常用地址，将使用「{{ deliveryLocation.label }}」作为默认配送信息，或
                <button type="button" @click="locationModalOpen = true" class="text-[#007185] underline">
                  立即新增地址
                </button>
              </div>
            </template>
            <div v-else class="text-xs text-[#565959]">
              当前配送至：<b class="text-[#0F1111]">{{ deliveryLocation.label }}</b>
            </div>
          </div>

          <div class="text-xs text-[#067D62] flex items-start gap-1.5">
            <span>✓</span>
            <span>您的美妆订单符合免运费配送条件</span>
          </div>
          <div class="text-[17px] text-[#0F1111]">
            小计（{{ cartSelectedCount }} 件）：
            <b class="font-bold">${{ cartSubtotal.toFixed(2) }}</b>
          </div>

          <button
            v-if="authUser"
            type="button"
            @click="submitCloudOrder"
            :disabled="cartSelectedCount === 0 || submittingOrder"
            class="amz-btn-yellow w-full py-2 rounded-[7px] text-[13px] font-medium disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {{ submittingOrder ? '正在提交订单…' : '提交模拟订单' }}
          </button>
          <button
            v-else
            type="button"
            @click="router.push('/auth/login')"
            :disabled="cartSelectedCount === 0"
            class="amz-btn-yellow w-full py-2 rounded-[7px] text-[13px] font-medium disabled:opacity-50 disabled:cursor-not-allowed"
          >
            登录后提交模拟订单
          </button>

          <div class="text-[11px] text-[#565959]">
            提交模拟订单将生成订单快照并自动写入购买偏好反馈（无真实扣款）
          </div>
        </div>

        <!-- 顺便逛逛推荐 -->
        <div v-if="rec.items.length" class="bg-white p-4 border border-[#E7E7E7]">
          <h3 class="text-sm font-bold text-[#0F1111] mb-3">为您搭配的美妆好物</h3>
          <div class="space-y-3">
            <div
              v-for="p in rec.items.slice(0, 4)"
              :key="'cr-' + p.item_id"
              class="flex gap-2.5 items-start"
            >
              <router-link :to="`/product/${p.item_id}`" class="w-14 h-14 bg-[#F7F7F7] p-1 shrink-0 flex items-center justify-center">
                <img :src="p.image_url" @error="onImgError" class="max-w-full max-h-full object-contain" />
              </router-link>
              <div class="min-w-0 flex-1">
                <router-link :to="`/product/${p.item_id}`" class="text-xs text-[#007185] hover:text-[#C7511F] line-clamp-2 leading-snug">
                  {{ primaryTitle(p) }}
                </router-link>
                <div class="mt-0.5 flex items-center justify-between gap-2">
                  <PriceTag :price="p.price" />
                  <button
                    type="button"
                    @click="addToCart(p, 1)"
                    class="amz-btn-yellow px-2 py-0.5 rounded text-[11px]"
                  >
                    加购
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </aside>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api, apiCreateOrder } from '../api/client'
import PriceTag from '../components/PriceTag.vue'
import {
  addToCart,
  addressesLoading,
  authUser,
  cart,
  cartSelectedCount,
  cartSubtotal,
  clearSelectedCart,
  cloudAddresses,
  currentUserId,
  deliveryLocation,
  loadCloudAddresses,
  loadRecommend,
  locationModalOpen,
  onImgError,
  primaryTitle,
  rec,
  removeFromCart,
  selectSavedAddress,
  setUserCount,
  toast,
  toggleCartItem,
  toggleSelectAll,
  updateCartQty,
} from '../stores/appStore'

const router = useRouter()
const submittingOrder = ref(false)
const selectedAddrId = ref('')

const activeAddressObj = computed(() =>
  cloudAddresses.value.find((a) => String(a.id) === String(selectedAddrId.value)) || null
)

watch(
  [cloudAddresses, () => deliveryLocation.selectedAddressId],
  ([list, locId]) => {
    if (!list.length) {
      selectedAddrId.value = ''
      return
    }
    const match =
      list.find((a) => String(a.id) === String(locId)) ||
      list.find((a) => a.is_default) ||
      list[0]
    selectedAddrId.value = match ? match.id : ''
  },
  { immediate: true }
)

watch(selectedAddrId, (id) => {
  const found = cloudAddresses.value.find((a) => String(a.id) === String(id))
  if (found) selectSavedAddress(found)
})

const allSelected = computed(
  () => cart.value.length > 0 && cart.value.every((it) => it.selected !== false)
)

async function moveToWishlist(item) {
  try {
    const res = await api('/api/interactions', {
      method: 'POST',
      body: JSON.stringify({
        user_id: currentUserId.value,
        item_id: item.item_id,
        rating: 5.0,
        action_type: 'fav',
      }),
    })
    setUserCount(res.interaction_count)
    removeFromCart(item.item_id)
    loadRecommend()
    toast('已移入心愿单，推荐已同步更新')
  } catch (e) {
    removeFromCart(item.item_id)
    toast('已从购物车移除（收藏状态未同步：' + e.message + '）', 'error')
  }
}

async function submitCloudOrder() {
  if (cartSelectedCount.value <= 0 || submittingOrder.value) return
  if (!authUser.value) {
    router.push('/auth/login')
    return
  }

  submittingOrder.value = true
  try {
    const selectedItems = cart.value.filter((it) => it.selected !== false)
    const payload = {
      items: selectedItems.map((it) => ({
        item_id: it.item_id,
        qty: Math.max(1, Math.min(99, Number(it.qty) || 1)),
      })),
    }
    if (activeAddressObj.value) {
      payload.address_id = activeAddressObj.value.id
      payload.address_snapshot = {
        label: activeAddressObj.value.label || '默认',
        recipient: activeAddressObj.value.recipient,
        region: activeAddressObj.value.region,
        detail: activeAddressObj.value.detail,
        zip_code: activeAddressObj.value.zip_code || '',
        phone: activeAddressObj.value.phone || '',
      }
    } else {
      payload.address_snapshot = {
        label: '默认',
        recipient: authUser.value.username || '会员',
        region: deliveryLocation.region || '中国大陆',
        detail: deliveryLocation.label || '默认配送地点',
        zip_code: deliveryLocation.zip || '',
        phone: '',
      }
    }

    const order = await apiCreateOrder(payload)
    clearSelectedCart(true)
    loadRecommend()
    toast(`订单 ${order.order_id} 创建成功！`)
    router.push('/orders')
  } catch (e) {
    toast('提交订单失败：' + e.message, 'error')
  } finally {
    submittingOrder.value = false
  }
}

onMounted(() => {
  if (authUser.value && !cloudAddresses.value.length) {
    loadCloudAddresses()
  }
})
</script>
