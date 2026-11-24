<template>
  <transition name="fade">
    <div
      v-if="locationModalOpen"
      role="dialog"
      aria-modal="true"
      aria-label="选择您的配送地点"
      class="fixed inset-0 z-50 bg-black/55 flex items-center justify-center p-4"
      @click.self="locationModalOpen = false"
    >
      <div class="bg-white rounded-xl border border-[#D5D9D9] shadow-2xl w-full max-w-[430px] overflow-hidden text-[#0F1111]">
        <!-- 顶部灰底标题栏 -->
        <div class="bg-[#F0F2F2] border-b border-[#D5D9D9] px-5 py-3.5 flex items-center justify-between">
          <h3 class="text-[16px] font-bold text-[#0F1111]">选择您的配送地点</h3>
          <button
            type="button"
            @click="locationModalOpen = false"
            aria-label="关闭配送地点弹窗"
            class="w-8 h-8 rounded-lg hover:bg-[#E3E6E6] text-[#0F1111] flex items-center justify-center text-lg leading-none"
          >
            ✕
          </button>
        </div>

        <!-- 主体内容区 -->
        <div class="p-5 space-y-4 text-[13px] max-h-[82vh] overflow-y-auto">
          <p class="text-[#565959] leading-snug">
            不同地区的配送选项与配送时效可能有所不同
          </p>

          <!-- 未登录：登录引导按钮 -->
          <div v-if="!authUser">
            <button
              type="button"
              @click="goToLogin"
              class="amz-btn-yellow w-full py-2 rounded-full text-[13px] font-medium"
            >
              登录以管理您的云端收货地址
            </button>
          </div>

          <!-- 已登录：云端 user_addresses 列表 + 新增地址 -->
          <div v-else class="space-y-2.5">
            <div class="flex items-center justify-between">
              <span class="text-xs font-bold text-[#0F1111]">云端收货地址簿</span>
              <div class="flex items-center gap-3">
                <router-link
                  to="/account"
                  @click="locationModalOpen = false"
                  class="text-xs text-[#565959] hover:text-[#C7511F] hover:underline"
                >
                  管理全部
                </router-link>
                <button
                  type="button"
                  @click="toggleAddingAddr"
                  class="text-xs text-[#007185] hover:text-[#C7511F] hover:underline font-medium"
                >
                  {{ addingAddr ? '取消新增' : '+ 新增收货地址' }}
                </button>
              </div>
            </div>

            <form
              v-if="addingAddr"
              @submit.prevent="submitNewAddress"
              class="p-3 rounded-lg border border-[#D5D9D9] bg-[#F7F7F7] space-y-2"
            >
              <div class="grid grid-cols-2 gap-2">
                <div>
                  <input
                    v-model.trim="newAddr.recipient"
                    @input="addrTouched.recipient = true"
                    @blur="addrTouched.recipient = true"
                    type="text"
                    maxlength="30"
                    placeholder="收件人姓名（2~30字）"
                    class="w-full px-2.5 py-1.5 rounded border bg-white text-xs outline-none transition"
                    :class="fieldBorder(addrTouched.recipient, addrErrors.recipient, newAddr.recipient)"
                  />
                  <div v-if="addrTouched.recipient && addrErrors.recipient" role="alert" class="text-[10px] text-[#C40000] mt-0.5">
                    {{ addrErrors.recipient }}
                  </div>
                </div>
                <div>
                  <input
                    v-model.trim="newAddr.region"
                    @input="addrTouched.region = true"
                    @blur="addrTouched.region = true"
                    type="text"
                    maxlength="30"
                    placeholder="省市地区（如 上海市浦东新区）"
                    class="w-full px-2.5 py-1.5 rounded border bg-white text-xs outline-none transition"
                    :class="fieldBorder(addrTouched.region, addrErrors.region, newAddr.region)"
                  />
                  <div v-if="addrTouched.region && addrErrors.region" role="alert" class="text-[10px] text-[#C40000] mt-0.5">
                    {{ addrErrors.region }}
                  </div>
                </div>
              </div>

              <div class="grid grid-cols-2 gap-2">
                <input
                  v-model.trim="newAddr.label"
                  type="text"
                  maxlength="16"
                  placeholder="标签（家 / 公司 / 默认）"
                  class="w-full px-2.5 py-1.5 rounded border border-[#888C8C] focus:border-[#007185] bg-white text-xs outline-none"
                />
                <div>
                  <input
                    v-model.trim="newAddr.phone"
                    @input="addrTouched.phone = true"
                    @blur="addrTouched.phone = true"
                    type="text"
                    maxlength="20"
                    placeholder="联系电话（选填）"
                    class="w-full px-2.5 py-1.5 rounded border bg-white text-xs outline-none transition"
                    :class="newAddr.phone ? fieldBorder(addrTouched.phone, addrErrors.phone, newAddr.phone) : 'border-[#888C8C] focus:border-[#007185]'"
                  />
                  <div v-if="addrTouched.phone && addrErrors.phone" role="alert" class="text-[10px] text-[#C40000] mt-0.5">
                    {{ addrErrors.phone }}
                  </div>
                </div>
              </div>

              <div>
                <input
                  v-model.trim="newAddr.detail"
                  @input="addrTouched.detail = true"
                  @blur="addrTouched.detail = true"
                  type="text"
                  maxlength="120"
                  placeholder="详细街道门牌号（至少 4 字）"
                  class="w-full px-2.5 py-1.5 rounded border bg-white text-xs outline-none transition"
                  :class="fieldBorder(addrTouched.detail, addrErrors.detail, newAddr.detail)"
                />
                <div v-if="addrTouched.detail && addrErrors.detail" role="alert" class="text-[10px] text-[#C40000] mt-0.5">
                  {{ addrErrors.detail }}
                </div>
              </div>

              <div class="flex items-start gap-2">
                <div class="flex-1">
                  <input
                    v-model.trim="newAddr.zip_code"
                    @input="addrTouched.zip_code = true"
                    @blur="addrTouched.zip_code = true"
                    type="text"
                    maxlength="6"
                    placeholder="邮编（选填，5~6位数字）"
                    class="w-full px-2.5 py-1.5 rounded border bg-white text-xs outline-none transition"
                    :class="newAddr.zip_code ? fieldBorder(addrTouched.zip_code, addrErrors.zip_code, newAddr.zip_code) : 'border-[#888C8C] focus:border-[#007185]'"
                  />
                  <div v-if="addrTouched.zip_code && addrErrors.zip_code" role="alert" class="text-[10px] text-[#C40000] mt-0.5">
                    {{ addrErrors.zip_code }}
                  </div>
                </div>
                <button
                  type="submit"
                  :disabled="!addrFormValid || savingAddr"
                  class="amz-btn-yellow px-3.5 py-1.5 rounded-full text-xs font-medium disabled:opacity-50 disabled:cursor-not-allowed shrink-0"
                >
                  {{ savingAddr ? '保存中…' : '保存地址' }}
                </button>
              </div>
            </form>

            <div v-if="addressesLoading && !cloudAddresses.length" class="space-y-2">
              <div v-for="n in 2" :key="'ak-' + n" class="h-14 rounded-lg skeleton" />
            </div>

            <div
              v-else-if="addressesError && !cloudAddresses.length"
              class="p-3 rounded-lg bg-[#FFF5EE] border border-[#FAD8C4] text-xs text-[#C7511F] flex items-center justify-between"
            >
              <span>地址加载失败：{{ addressesError }}</span>
              <button type="button" @click="loadCloudAddresses" class="underline font-medium">重试</button>
            </div>

            <div v-else-if="cloudAddresses.length" class="space-y-1.5 max-h-44 overflow-y-auto pr-0.5">
              <button
                v-for="addr in cloudAddresses"
                :key="addr.id"
                type="button"
                @click="pickCloudAddress(addr)"
                class="w-full text-left p-2.5 rounded-lg border text-xs transition"
                :class="
                  String(deliveryLocation.selectedAddressId) === String(addr.id)
                    ? 'border-[#007185] bg-[#F0F8FF]'
                    : 'border-[#D5D9D9] bg-white hover:bg-[#F7F7F7]'
                "
              >
                <div class="flex items-center justify-between gap-2">
                  <div class="font-bold text-[#0F1111] truncate">
                    {{ addr.recipient }} · {{ addr.region }}
                    <span v-if="addr.zip_code" class="font-normal text-[#565959]">({{ addr.zip_code }})</span>
                  </div>
                  <span
                    v-if="addr.is_default"
                    class="px-1.5 py-0.5 rounded bg-[#E8F5E9] text-[#067D62] text-[10px] shrink-0"
                  >
                    默认
                  </span>
                </div>
                <div class="text-[#565959] truncate mt-0.5">
                  <span v-if="addr.label" class="text-[#007185] mr-1">[{{ addr.label }}]</span>
                  {{ addr.detail }}
                </div>
              </button>
            </div>

            <div v-else-if="!addingAddr" class="p-2.5 rounded-lg bg-[#F7F7F7] border border-[#E7E7E7] text-xs text-[#565959]">
              暂无云端收货地址，可点击右上角新增，或使用下方邮编 / 地区选择
            </div>
          </div>

          <!-- 分隔线：或输入邮编 -->
          <div class="flex items-center gap-2.5 text-xs text-[#565959]">
            <div class="flex-1 h-px bg-[#E7E7E7]" />
            <span>或输入邮编</span>
            <div class="flex-1 h-px bg-[#E7E7E7]" />
          </div>

          <form @submit.prevent="submitZip" class="space-y-1.5">
            <div class="flex items-center gap-2">
              <input
                v-model.trim="zipInput"
                @input="onZipInput"
                @blur="zipTouched = true"
                type="text"
                maxlength="6"
                placeholder="输入 6 位邮编（如 200000）"
                class="flex-1 px-3 py-1.5 rounded-lg border text-[13px] outline-none transition"
                :class="
                  zipTouched && !zipPreview.ok
                    ? 'border-[#C40000] ring-1 ring-[#C40000]/20'
                    : zipInput && zipPreview.ok
                    ? 'border-[#067D62] ring-1 ring-[#067D62]/20'
                    : 'border-[#888C8C] focus:border-[#007185] focus:ring-2 focus:ring-[#C8F3FA]'
                "
              />
              <button
                type="submit"
                :disabled="!zipPreview.ok"
                class="px-5 py-1.5 rounded-full border border-[#888C8C] bg-white hover:bg-[#F7F7F7] text-[13px] font-medium shrink-0 disabled:opacity-45 disabled:cursor-not-allowed"
              >
                应用
              </button>
            </div>
            <div v-if="zipTouched && !zipPreview.ok" role="alert" class="text-[11px] text-[#C40000]">
              {{ zipPreview.message }}
            </div>
            <div v-else-if="zipAppliedMsg" class="text-[11px] text-[#067D62] font-medium">
              {{ zipAppliedMsg }}
            </div>
            <div v-else-if="zipInput && zipPreview.ok" class="text-[11px] text-[#067D62]">
              ✓ 将设为：{{ zipPreview.label }}
            </div>
          </form>

          <!-- 分隔线：或选择配送国家/地区 -->
          <div class="flex items-center gap-2.5 text-xs text-[#565959]">
            <div class="flex-1 h-px bg-[#E7E7E7]" />
            <span>或选择配送国家 / 地区</span>
            <div class="flex-1 h-px bg-[#E7E7E7]" />
          </div>

          <div>
            <select
              v-model="selectedRegion"
              @change="onRegionChange"
              aria-label="选择配送国家或地区"
              class="w-full px-3 py-2 rounded-lg border border-[#888C8C] bg-[#F0F2F2] hover:bg-[#E3E6E6] text-[13px] outline-none focus:border-[#007185] cursor-pointer"
            >
              <option v-for="reg in DELIVERY_REGIONS" :key="reg" :value="reg">
                {{ reg }}
              </option>
            </select>
          </div>

          <!-- 右下角「完成」按钮 -->
          <div class="pt-1 flex justify-end">
            <button
              type="button"
              @click="finish"
              class="amz-btn-yellow px-5 py-1.5 rounded-full text-[13px] font-medium"
            >
              完成
            </button>
          </div>
        </div>
      </div>
    </div>
  </transition>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  addressesError,
  addressesLoading,
  applyDeliveryZip,
  authUser,
  cloudAddresses,
  createCloudAddress,
  DELIVERY_REGIONS,
  deliveryLocation,
  loadCloudAddresses,
  locationModalOpen,
  previewDeliveryZip,
  selectSavedAddress,
  setDeliveryRegion,
  toast,
  updateCloudAddress,
} from '../stores/appStore'

const router = useRouter()

const zipInput = ref('')
const zipTouched = ref(false)
const zipAppliedMsg = ref('')
const selectedRegion = ref('中国大陆')
const addingAddr = ref(false)
const savingAddr = ref(false)
const newAddr = reactive({
  label: '默认',
  recipient: '',
  region: '',
  detail: '',
  zip_code: '',
  phone: '',
})
const addrTouched = reactive({
  recipient: false,
  region: false,
  detail: false,
  zip_code: false,
  phone: false,
})

const zipPreview = computed(() => previewDeliveryZip(zipInput.value))

const addrErrors = computed(() => {
  const errs = { recipient: '', region: '', detail: '', zip_code: '', phone: '' }
  const r = (newAddr.recipient || '').trim()
  if (r.length < 2 || r.length > 30) errs.recipient = '请输入 2~30 字收件人姓名'
  const reg = (newAddr.region || '').trim()
  if (reg.length < 2 || reg.length > 30) errs.region = '请输入 2~30 字省市地区'
  const d = (newAddr.detail || '').trim()
  if (d.length < 4) errs.detail = '请填写至少 4 字详细地址'
  const z = (newAddr.zip_code || '').trim()
  if (z && !/^\d{5,6}$/.test(z)) errs.zip_code = '邮编需为 5~6 位纯数字'
  const ph = (newAddr.phone || '').trim()
  if (ph && !/^[0-9+\-\s]{6,20}$/.test(ph)) errs.phone = '请输入 6~20 位有效电话'
  return errs
})

const addrFormValid = computed(
  () =>
    !addrErrors.value.recipient &&
    !addrErrors.value.region &&
    !addrErrors.value.detail &&
    !addrErrors.value.zip_code &&
    !addrErrors.value.phone
)

function fieldBorder(touched, err, val) {
  if (touched && err) return 'border-[#C40000] ring-1 ring-[#C40000]/20'
  if (val && !err) return 'border-[#067D62]'
  return 'border-[#888C8C] focus:border-[#007185]'
}

watch(locationModalOpen, (open) => {
  if (open) {
    zipInput.value = deliveryLocation.zip || ''
    zipTouched.value = false
    zipAppliedMsg.value = ''
    selectedRegion.value = deliveryLocation.region || '中国大陆'
    addingAddr.value = false
    resetAddrForm()
    if (authUser.value) {
      loadCloudAddresses()
    }
  }
})

function resetAddrForm() {
  newAddr.label = '默认'
  newAddr.recipient = ''
  newAddr.region = ''
  newAddr.detail = ''
  newAddr.zip_code = ''
  newAddr.phone = ''
  addrTouched.recipient = false
  addrTouched.region = false
  addrTouched.detail = false
  addrTouched.zip_code = false
  addrTouched.phone = false
}

function toggleAddingAddr() {
  addingAddr.value = !addingAddr.value
  resetAddrForm()
}

function onZipInput() {
  zipTouched.value = true
  zipAppliedMsg.value = ''
}

function goToLogin() {
  locationModalOpen.value = false
  router.push('/auth/login')
}

function submitZip() {
  zipTouched.value = true
  zipAppliedMsg.value = ''
  if (!zipPreview.value.ok) return
  const res = applyDeliveryZip(zipInput.value)
  if (!res.ok) return
  selectedRegion.value = deliveryLocation.region
  zipAppliedMsg.value = `已更新配送地点为：${res.label}`
  toast(`配送地点已更新为：${res.label}`)
}

function onRegionChange() {
  zipTouched.value = false
  zipAppliedMsg.value = ''
  zipInput.value = ''
  setDeliveryRegion(selectedRegion.value)
}

async function pickCloudAddress(addr) {
  selectSavedAddress(addr)
  zipInput.value = addr.zip_code || ''
  zipTouched.value = false
  zipAppliedMsg.value = ''
  selectedRegion.value = addr.region || '中国大陆'
  toast(`已选择收货地址：${deliveryLocation.label}`)
  if (!addr.is_default && authUser.value) {
    try {
      await updateCloudAddress(addr.id, {
        label: addr.label || '默认',
        recipient: addr.recipient,
        region: addr.region,
        detail: addr.detail || '',
        zip_code: addr.zip_code || '',
        phone: addr.phone || '',
        is_default: true,
      })
    } catch {
      // non-fatal
    }
  }
}

async function submitNewAddress() {
  addrTouched.recipient = true
  addrTouched.region = true
  addrTouched.detail = true
  addrTouched.zip_code = true
  addrTouched.phone = true
  if (!addrFormValid.value || savingAddr.value) return
  savingAddr.value = true
  try {
    await createCloudAddress({
      label: newAddr.label || '默认',
      recipient: newAddr.recipient,
      region: newAddr.region,
      detail: newAddr.detail,
      zip_code: newAddr.zip_code,
      phone: newAddr.phone,
      is_default: true,
    })
    resetAddrForm()
    addingAddr.value = false
    toast(`已保存并同步云端默认地址：${deliveryLocation.label}`)
  } catch (e) {
    toast('保存地址失败：' + e.message, 'error')
  } finally {
    savingAddr.value = false
  }
}

function finish() {
  if (selectedRegion.value && !zipInput.value && !deliveryLocation.selectedAddressId) {
    setDeliveryRegion(selectedRegion.value)
  }
  locationModalOpen.value = false
}
</script>
