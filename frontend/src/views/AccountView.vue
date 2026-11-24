<template>
  <div class="max-w-[1100px] mx-auto px-3 sm:px-5 py-6 min-h-[70vh]">
    <!-- 未登录引导 -->
    <div v-if="!authUser" class="bg-white border border-[#E7E7E7] p-8 text-center">
      <div class="text-4xl mb-3">👤</div>
      <h1 class="text-xl font-bold text-[#0F1111]">登录以管理您的个人中心</h1>
      <p class="text-xs text-[#565959] mt-1">
        支持修改展示昵称、修改密码、云端收货地址簿管理及美妆兴趣偏好设置
      </p>
      <div class="mt-4 flex items-center justify-center gap-3">
        <router-link to="/auth/login" class="amz-btn-yellow px-5 py-2 rounded-[7px] text-xs font-medium">
          立即登录
        </router-link>
        <router-link
          to="/auth/register"
          class="px-5 py-2 rounded-[7px] border border-[#D5D9D9] bg-white hover:bg-[#F7F7F7] text-xs font-medium"
        >
          免费注册
        </router-link>
      </div>
    </div>

    <div v-else class="space-y-5">
      <!-- 顶部账号概览 -->
      <section class="bg-white border border-[#E7E7E7] p-5 md:p-6 flex flex-wrap items-center justify-between gap-4">
        <div class="flex items-center gap-3.5">
          <div class="w-12 h-12 rounded-full bg-[#232F3E] text-white flex items-center justify-center text-lg font-bold">
            {{ (authUser.username || 'U').slice(0, 1).toUpperCase() }}
          </div>
          <div>
            <h1 class="text-xl font-bold text-[#0F1111]">{{ authUser.username }}</h1>
            <div class="text-xs text-[#565959] font-mono">
              @{{ authUser.login_name }} · ID: {{ authUser.user_id }}
            </div>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-2 text-xs">
          <router-link
            to="/orders"
            class="px-3.5 py-1.5 rounded-[7px] border border-[#D5D9D9] bg-[#F7F7F7] hover:bg-[#EAEDED] font-medium"
          >
            📦 我的订单
          </router-link>
          <button
            type="button"
            @click="prefModalOpen = true"
            class="px-3.5 py-1.5 rounded-[7px] border border-[#D5D9D9] bg-[#F7F7F7] hover:bg-[#EAEDED] font-medium"
          >
            🎯 美妆兴趣偏好 ({{ authUser.preferred_categories?.length || 0 }})
          </button>
          <button
            type="button"
            @click="handleLogout"
            class="px-3.5 py-1.5 rounded-[7px] border border-[#D5D9D9] bg-white hover:bg-[#F7F7F7] text-[#565959]"
          >
            退出登录
          </button>
        </div>
      </section>

      <div class="grid grid-cols-1 md:grid-cols-2 gap-5">
        <!-- 1. 修改展示昵称 & 偏好快捷区 -->
        <section class="bg-white border border-[#E7E7E7] p-5 space-y-4">
          <h2 class="text-base font-bold text-[#0F1111] pb-2 border-b border-[#E7E7E7]">
            基本资料与美妆偏好
          </h2>

          <form @submit.prevent="submitNickname" class="space-y-2.5">
            <div class="flex items-center justify-between">
              <label class="text-xs font-bold text-[#0F1111]">展示昵称</label>
              <span class="text-[11px]" :class="nickInput.length > 20 ? 'text-[#C40000]' : 'text-[#565959]'">
                {{ nickInput.length }} / 20
              </span>
            </div>
            <div class="flex gap-2">
              <input
                v-model.trim="nickInput"
                @input="nickTouched = true"
                @blur="nickTouched = true"
                type="text"
                maxlength="25"
                placeholder="请输入 1~20 字昵称"
                class="flex-1 px-3 py-1.5 rounded-[4px] border text-xs outline-none transition"
                :class="fieldBorder(nickTouched, nickError, nickInput)"
              />
              <button
                type="submit"
                :disabled="Boolean(nickError) || savingNick || nickInput === authUser.username"
                class="amz-btn-yellow px-4 py-1.5 rounded-[7px] text-xs font-medium disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {{ savingNick ? '保存中…' : '保存昵称' }}
              </button>
            </div>
            <div v-if="nickTouched && nickError" role="alert" class="text-[11px] text-[#C40000]">
              {{ nickError }}
            </div>
          </form>

          <div class="pt-3 border-t border-[#E7E7E7]">
            <div class="flex items-center justify-between mb-2">
              <span class="text-xs font-bold text-[#0F1111]">已选美妆兴趣偏好</span>
              <button
                type="button"
                @click="prefModalOpen = true"
                class="text-xs text-[#007185] hover:text-[#C7511F] hover:underline font-medium"
              >
                编辑偏好 ›
              </button>
            </div>
            <div v-if="authUser.preferred_categories?.length" class="flex flex-wrap gap-1.5">
              <span
                v-for="cat in authUser.preferred_categories"
                :key="'ac-' + cat"
                class="px-2.5 py-1 rounded-full bg-[#F7F7F7] border border-[#D5D9D9] text-xs"
              >
                {{ CATEGORY_EMOJI[cat] || '' }} {{ cat }}
              </span>
            </div>
            <div v-else class="text-xs text-[#565959]">暂未设置偏好分类，点击右上角即可定制。</div>
          </div>
        </section>

        <!-- 2. 修改登录密码（含实时校验） -->
        <section class="bg-white border border-[#E7E7E7] p-5 space-y-3">
          <h2 class="text-base font-bold text-[#0F1111] pb-2 border-b border-[#E7E7E7]">
            修改登录密码
          </h2>

          <form @submit.prevent="submitPassword" class="space-y-3 text-xs">
            <div>
              <label class="block font-bold text-[#0F1111] mb-1">当前密码</label>
              <input
                v-model="pwdForm.old_password"
                @input="pwdTouched.old = true"
                @blur="pwdTouched.old = true"
                :type="showPwd ? 'text' : 'password'"
                autocomplete="current-password"
                placeholder="请输入当前密码"
                class="w-full px-3 py-1.5 rounded-[4px] border outline-none transition"
                :class="fieldBorder(pwdTouched.old, pwdErrors.old, pwdForm.old_password)"
              />
              <div v-if="pwdTouched.old && pwdErrors.old" role="alert" class="text-[11px] text-[#C40000] mt-0.5">
                {{ pwdErrors.old }}
              </div>
            </div>

            <div>
              <div class="flex items-center justify-between mb-1">
                <label class="font-bold text-[#0F1111]">新密码（6~64位）</label>
                <button
                  type="button"
                  @click="showPwd = !showPwd"
                  class="text-[#007185] hover:text-[#C7511F]"
                >
                  {{ showPwd ? '隐藏密码' : '显示密码' }}
                </button>
              </div>
              <input
                v-model="pwdForm.new_password"
                @input="pwdTouched.next = true"
                @blur="pwdTouched.next = true"
                :type="showPwd ? 'text' : 'password'"
                autocomplete="new-password"
                placeholder="请输入新密码"
                class="w-full px-3 py-1.5 rounded-[4px] border outline-none transition"
                :class="fieldBorder(pwdTouched.next, pwdErrors.next, pwdForm.new_password)"
              />
              <div v-if="pwdTouched.next && pwdErrors.next" role="alert" class="text-[11px] text-[#C40000] mt-0.5">
                {{ pwdErrors.next }}
              </div>
            </div>

            <div>
              <label class="block font-bold text-[#0F1111] mb-1">确认新密码</label>
              <input
                v-model="pwdForm.confirm_password"
                @input="pwdTouched.confirm = true"
                @blur="pwdTouched.confirm = true"
                :type="showPwd ? 'text' : 'password'"
                autocomplete="new-password"
                placeholder="请再次输入新密码"
                class="w-full px-3 py-1.5 rounded-[4px] border outline-none transition"
                :class="fieldBorder(pwdTouched.confirm, pwdErrors.confirm, pwdForm.confirm_password)"
              />
              <div v-if="pwdTouched.confirm && pwdErrors.confirm" role="alert" class="text-[11px] text-[#C40000] mt-0.5">
                {{ pwdErrors.confirm }}
              </div>
            </div>

            <button
              type="submit"
              :disabled="!pwdFormValid || savingPwd"
              class="amz-btn-yellow px-4 py-1.5 rounded-[7px] font-medium disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {{ savingPwd ? '提交中…' : '更新密码' }}
            </button>
          </form>
        </section>
      </div>

      <!-- 3. 云端收货地址簿 CRUD -->
      <section class="bg-white border border-[#E7E7E7] p-5 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-[#E7E7E7]">
          <div>
            <h2 class="text-base font-bold text-[#0F1111]">收货地址簿管理</h2>
            <p class="text-xs text-[#565959]">支持新增、编辑、删除与一键设为默认配送地址</p>
          </div>
          <button
            type="button"
            @click="startCreateAddress"
            class="amz-btn-yellow px-4 py-1.5 rounded-[7px] text-xs font-medium"
          >
            {{ addrFormOpen && !editingId ? '收起表单' : '+ 新增收货地址' }}
          </button>
        </div>

        <!-- 新增 / 编辑地址表单 -->
        <form
          v-if="addrFormOpen"
          @submit.prevent="submitAddressForm"
          class="p-4 rounded-[6px] border border-[#D5D9D9] bg-[#F7F7F7] space-y-3 text-xs"
        >
          <div class="font-bold text-[#0F1111]">
            {{ editingId ? '编辑收货地址' : '新增收货地址' }}
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label class="block text-[#565959] mb-1">地址标签</label>
              <input
                v-model.trim="addrForm.label"
                type="text"
                maxlength="16"
                placeholder="默认 / 家 / 公司"
                class="w-full px-3 py-1.5 rounded border border-[#888C8C] focus:border-[#007185] bg-white outline-none"
              />
            </div>
            <div>
              <label class="block text-[#565959] mb-1">收件人姓名 *</label>
              <input
                v-model.trim="addrForm.recipient"
                @input="addrTouched.recipient = true"
                @blur="addrTouched.recipient = true"
                type="text"
                maxlength="30"
                placeholder="2~30字"
                class="w-full px-3 py-1.5 rounded border bg-white outline-none"
                :class="fieldBorder(addrTouched.recipient, addrErrors.recipient, addrForm.recipient)"
              />
              <div v-if="addrTouched.recipient && addrErrors.recipient" role="alert" class="text-[11px] text-[#C40000] mt-0.5">
                {{ addrErrors.recipient }}
              </div>
            </div>
            <div>
              <label class="block text-[#565959] mb-1">联系电话</label>
              <input
                v-model.trim="addrForm.phone"
                @input="addrTouched.phone = true"
                @blur="addrTouched.phone = true"
                type="text"
                maxlength="20"
                placeholder="选填，6~20位"
                class="w-full px-3 py-1.5 rounded border bg-white outline-none"
                :class="addrForm.phone ? fieldBorder(addrTouched.phone, addrErrors.phone, addrForm.phone) : 'border-[#888C8C] focus:border-[#007185]'"
              />
              <div v-if="addrTouched.phone && addrErrors.phone" role="alert" class="text-[11px] text-[#C40000] mt-0.5">
                {{ addrErrors.phone }}
              </div>
            </div>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label class="block text-[#565959] mb-1">省市地区 *</label>
              <input
                v-model.trim="addrForm.region"
                @input="addrTouched.region = true"
                @blur="addrTouched.region = true"
                type="text"
                maxlength="30"
                placeholder="如 上海市浦东新区"
                class="w-full px-3 py-1.5 rounded border bg-white outline-none"
                :class="fieldBorder(addrTouched.region, addrErrors.region, addrForm.region)"
              />
              <div v-if="addrTouched.region && addrErrors.region" role="alert" class="text-[11px] text-[#C40000] mt-0.5">
                {{ addrErrors.region }}
              </div>
            </div>
            <div>
              <label class="block text-[#565959] mb-1">详细地址 *</label>
              <input
                v-model.trim="addrForm.detail"
                @input="addrTouched.detail = true"
                @blur="addrTouched.detail = true"
                type="text"
                maxlength="120"
                placeholder="街道门牌号，至少 4 字"
                class="w-full px-3 py-1.5 rounded border bg-white outline-none"
                :class="fieldBorder(addrTouched.detail, addrErrors.detail, addrForm.detail)"
              />
              <div v-if="addrTouched.detail && addrErrors.detail" role="alert" class="text-[11px] text-[#C40000] mt-0.5">
                {{ addrErrors.detail }}
              </div>
            </div>
            <div>
              <label class="block text-[#565959] mb-1">邮编</label>
              <input
                v-model.trim="addrForm.zip_code"
                @input="addrTouched.zip_code = true"
                @blur="addrTouched.zip_code = true"
                type="text"
                maxlength="6"
                placeholder="选填，5~6位数字"
                class="w-full px-3 py-1.5 rounded border bg-white outline-none"
                :class="addrForm.zip_code ? fieldBorder(addrTouched.zip_code, addrErrors.zip_code, addrForm.zip_code) : 'border-[#888C8C] focus:border-[#007185]'"
              />
              <div v-if="addrTouched.zip_code && addrErrors.zip_code" role="alert" class="text-[11px] text-[#C40000] mt-0.5">
                {{ addrErrors.zip_code }}
              </div>
            </div>
          </div>

          <div class="flex flex-wrap items-center justify-between gap-2 pt-1">
            <label class="inline-flex items-center gap-1.5 cursor-pointer">
              <input v-model="addrForm.is_default" type="checkbox" class="w-4 h-4 accent-[#007185]" />
              <span>设为默认收货地址</span>
            </label>
            <div class="flex items-center gap-2">
              <button
                type="button"
                @click="addrFormOpen = false"
                class="px-4 py-1.5 rounded-[7px] border border-[#D5D9D9] bg-white hover:bg-[#EAEDED]"
              >
                取消
              </button>
              <button
                type="submit"
                :disabled="!addrFormValid || savingAddr"
                class="amz-btn-yellow px-4 py-1.5 rounded-[7px] font-medium disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {{ savingAddr ? '保存中…' : editingId ? '保存修改' : '确认添加' }}
              </button>
            </div>
          </div>
        </form>

        <!-- 地址列表 -->
        <div v-if="addressesLoading && !cloudAddresses.length" class="grid sm:grid-cols-2 gap-3">
          <div v-for="n in 2" :key="'ac-sk-' + n" class="h-28 rounded skeleton" />
        </div>

        <div
          v-else-if="addressesError && !cloudAddresses.length"
          class="p-4 rounded border border-[#FAD8C4] bg-[#FFF5EE] text-xs text-[#C7511F] flex items-center justify-between"
        >
          <span>地址列表加载失败：{{ addressesError }}</span>
          <button type="button" @click="loadCloudAddresses" class="underline font-medium">重试</button>
        </div>

        <div v-else-if="!cloudAddresses.length" class="py-8 text-center text-xs text-[#565959]">
          暂无收货地址，点击右上角「+ 新增收货地址」即可创建。
        </div>

        <div v-else class="grid sm:grid-cols-2 gap-3">
          <div
            v-for="addr in cloudAddresses"
            :key="'cad-' + addr.id"
            class="p-4 rounded-[6px] border flex flex-col justify-between gap-3 text-xs"
            :class="addr.is_default ? 'border-[#067D62] bg-[#F0FDF4]/40' : 'border-[#D5D9D9] bg-white'"
          >
            <div>
              <div class="flex items-center justify-between gap-2 mb-1">
                <div class="flex items-center gap-2">
                  <span class="font-bold text-sm text-[#0F1111]">{{ addr.recipient }}</span>
                  <span class="px-1.5 py-0.5 rounded bg-[#F0F2F2] text-[#565959]">{{ addr.label || '默认' }}</span>
                </div>
                <span
                  v-if="addr.is_default"
                  class="px-2 py-0.5 rounded bg-[#067D62] text-white text-[10px] font-semibold"
                >
                  默认地址
                </span>
              </div>
              <div class="text-[#0F1111]">{{ addr.region }} · {{ addr.detail }}</div>
              <div class="text-[#565959] mt-0.5">
                <span v-if="addr.phone">电话：{{ addr.phone }}</span>
                <span v-if="addr.phone && addr.zip_code"> · </span>
                <span v-if="addr.zip_code">邮编：{{ addr.zip_code }}</span>
              </div>
            </div>

            <div class="flex items-center gap-3 pt-2 border-t border-[#E7E7E7]">
              <button
                v-if="!addr.is_default"
                type="button"
                @click="setDefaultAddress(addr)"
                class="text-[#067D62] hover:underline font-medium"
              >
                设为默认
              </button>
              <button
                type="button"
                @click="startEditAddress(addr)"
                class="text-[#007185] hover:text-[#C7511F] hover:underline"
              >
                编辑
              </button>
              <button
                type="button"
                @click="removeAddress(addr)"
                class="text-[#C40000] hover:underline ml-auto"
              >
                删除
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- 4. 危险操作：注销账号 -->
      <section class="bg-white border border-[#FAD8C4] p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 class="text-sm font-bold text-[#C40000]">注销账号</h2>
          <p class="text-xs text-[#565959] mt-0.5">
            永久删除当前登录账号及其关联的个人评分、购物车、地址簿与订单记录，此操作不可恢复。
          </p>
        </div>
        <button
          type="button"
          @click="handleDeleteAccount"
          :disabled="deletingAccount"
          class="px-4 py-1.5 rounded-[7px] border border-[#C40000] text-[#C40000] hover:bg-[#FFF5F5] text-xs font-medium disabled:opacity-50"
        >
          {{ deletingAccount ? '正在注销…' : '注销我的账号' }}
        </button>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { apiDeleteAccount, apiUpdatePassword, apiUpdateProfile } from '../api/client'
import {
  addressesError,
  addressesLoading,
  authUser,
  CATEGORY_EMOJI,
  clearSession,
  cloudAddresses,
  createCloudAddress,
  currentUserId,
  deleteCloudAddress,
  loadCloudAddresses,
  logout,
  onUserChange,
  prefModalOpen,
  toast,
  updateCloudAddress,
  upsertAuthUserInList,
  users,
} from '../stores/appStore'

const router = useRouter()

// 昵称修改
const nickInput = ref('')
const nickTouched = ref(false)
const savingNick = ref(false)

watch(
  () => authUser.value?.username,
  (val) => {
    nickInput.value = val || ''
    nickTouched.value = false
  },
  { immediate: true }
)

const nickError = computed(() => {
  const n = (nickInput.value || '').trim()
  if (!n) return '昵称不能为空'
  if (n.length > 20) return '昵称长度不能超过 20 个字符'
  return ''
})

async function submitNickname() {
  nickTouched.value = true
  if (nickError.value || savingNick.value) return
  savingNick.value = true
  try {
    const updated = await apiUpdateProfile(nickInput.value.trim())
    authUser.value = updated
    upsertAuthUserInList(updated)
    toast('昵称已更新')
  } catch (e) {
    toast('更新昵称失败：' + e.message, 'error')
  } finally {
    savingNick.value = false
  }
}

// 密码修改
const showPwd = ref(false)
const savingPwd = ref(false)
const pwdForm = reactive({ old_password: '', new_password: '', confirm_password: '' })
const pwdTouched = reactive({ old: false, next: false, confirm: false })

const pwdErrors = computed(() => {
  const errs = { old: '', next: '', confirm: '' }
  if (!pwdForm.old_password) errs.old = '请输入当前密码'
  if (!pwdForm.new_password) errs.next = '请输入新密码'
  else if (pwdForm.new_password.length < 6 || pwdForm.new_password.length > 64) {
    errs.next = '新密码长度需在 6~64 位之间'
  }
  if (!pwdForm.confirm_password) errs.confirm = '请再次确认新密码'
  else if (pwdForm.confirm_password !== pwdForm.new_password) {
    errs.confirm = '两次输入的新密码不一致'
  }
  return errs
})

const pwdFormValid = computed(
  () => !pwdErrors.value.old && !pwdErrors.value.next && !pwdErrors.value.confirm
)

async function submitPassword() {
  pwdTouched.old = true
  pwdTouched.next = true
  pwdTouched.confirm = true
  if (!pwdFormValid.value || savingPwd.value) return
  savingPwd.value = true
  try {
    await apiUpdatePassword(pwdForm.old_password, pwdForm.new_password)
    pwdForm.old_password = ''
    pwdForm.new_password = ''
    pwdForm.confirm_password = ''
    pwdTouched.old = false
    pwdTouched.next = false
    pwdTouched.confirm = false
    toast('密码修改成功')
  } catch (e) {
    toast('密码修改失败：' + e.message, 'error')
  } finally {
    savingPwd.value = false
  }
}

// 地址簿 CRUD
const addrFormOpen = ref(false)
const editingId = ref(null)
const savingAddr = ref(false)
const addrForm = reactive({
  label: '默认',
  recipient: '',
  region: '',
  detail: '',
  zip_code: '',
  phone: '',
  is_default: true,
})
const addrTouched = reactive({
  recipient: false,
  region: false,
  detail: false,
  zip_code: false,
  phone: false,
})

const addrErrors = computed(() => {
  const errs = { recipient: '', region: '', detail: '', zip_code: '', phone: '' }
  const r = (addrForm.recipient || '').trim()
  if (r.length < 2 || r.length > 30) errs.recipient = '请输入 2~30 字收件人姓名'
  const reg = (addrForm.region || '').trim()
  if (reg.length < 2 || reg.length > 30) errs.region = '请输入 2~30 字省市地区'
  const d = (addrForm.detail || '').trim()
  if (d.length < 4) errs.detail = '请填写至少 4 字详细地址'
  const z = (addrForm.zip_code || '').trim()
  if (z && !/^\d{5,6}$/.test(z)) errs.zip_code = '邮编需为 5~6 位纯数字'
  const ph = (addrForm.phone || '').trim()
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

function resetAddrForm() {
  addrForm.label = '默认'
  addrForm.recipient = ''
  addrForm.region = ''
  addrForm.detail = ''
  addrForm.zip_code = ''
  addrForm.phone = ''
  addrForm.is_default = cloudAddresses.value.length === 0
  addrTouched.recipient = false
  addrTouched.region = false
  addrTouched.detail = false
  addrTouched.zip_code = false
  addrTouched.phone = false
}

function startCreateAddress() {
  if (addrFormOpen.value && !editingId.value) {
    addrFormOpen.value = false
    return
  }
  editingId.value = null
  resetAddrForm()
  addrFormOpen.value = true
}

function startEditAddress(addr) {
  editingId.value = addr.id
  addrForm.label = addr.label || '默认'
  addrForm.recipient = addr.recipient || ''
  addrForm.region = addr.region || ''
  addrForm.detail = addr.detail || ''
  addrForm.zip_code = addr.zip_code || ''
  addrForm.phone = addr.phone || ''
  addrForm.is_default = Boolean(addr.is_default)
  addrTouched.recipient = false
  addrTouched.region = false
  addrTouched.detail = false
  addrTouched.zip_code = false
  addrTouched.phone = false
  addrFormOpen.value = true
}

async function submitAddressForm() {
  addrTouched.recipient = true
  addrTouched.region = true
  addrTouched.detail = true
  addrTouched.zip_code = true
  addrTouched.phone = true
  if (!addrFormValid.value || savingAddr.value) return
  savingAddr.value = true
  try {
    const payload = {
      label: addrForm.label || '默认',
      recipient: addrForm.recipient,
      region: addrForm.region,
      detail: addrForm.detail,
      zip_code: addrForm.zip_code,
      phone: addrForm.phone,
      is_default: addrForm.is_default,
    }
    if (editingId.value) {
      await updateCloudAddress(editingId.value, payload)
      toast('收货地址已更新')
    } else {
      await createCloudAddress(payload)
      toast('新收货地址已保存')
    }
    addrFormOpen.value = false
    editingId.value = null
  } catch (e) {
    toast('保存地址失败：' + e.message, 'error')
  } finally {
    savingAddr.value = false
  }
}

async function setDefaultAddress(addr) {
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
    toast('已设为默认收货地址')
  } catch (e) {
    toast('设置失败：' + e.message, 'error')
  }
}

async function removeAddress(addr) {
  if (!window.confirm(`确定删除收货人「${addr.recipient}」的地址吗？`)) return
  try {
    await deleteCloudAddress(addr.id)
    toast('已删除收货地址')
  } catch (e) {
    toast('删除地址失败：' + e.message, 'error')
  }
}

// 退出登录 & 注销账号
const deletingAccount = ref(false)

function handleLogout() {
  logout()
  router.push('/')
}

async function handleDeleteAccount() {
  if (deletingAccount.value) return
  if (!window.confirm('确认永久注销当前账号？此操作将清空该账号的全部订单、地址与偏好数据，不可撤销。')) {
    return
  }
  deletingAccount.value = true
  try {
    await apiDeleteAccount()
    clearSession()
    const cold = users.value.find((u) => u.user_id === 'cold_start_user') || users.value[0]
    currentUserId.value = cold ? cold.user_id : 'cold_start_user'
    onUserChange(true)
    toast('账号已注销')
    router.push('/')
  } catch (e) {
    toast('注销失败：' + e.message, 'error')
  } finally {
    deletingAccount.value = false
  }
}

watch(
  () => authUser.value?.user_id,
  (uid) => {
    if (uid) loadCloudAddresses()
  }
)

onMounted(() => {
  if (authUser.value) {
    loadCloudAddresses()
  }
})
</script>
