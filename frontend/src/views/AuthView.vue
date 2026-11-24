<template>
  <div class="min-h-screen bg-white flex flex-col items-center px-4 py-6">
    <!-- 顶部极简居中 Logo -->
    <router-link to="/" class="mb-5 flex flex-col items-center">
      <div class="flex items-baseline gap-0.5">
        <span class="text-2xl font-bold text-[#0F1111]">智选美妆</span>
        <span class="text-sm font-bold text-[#E47911]">.beauty</span>
      </div>
      <svg class="w-24 h-3.5 -mt-0.5" viewBox="0 0 100 16" fill="none">
        <path d="M8 4 Q48 15 88 4" stroke="#FF9900" stroke-width="2.8" stroke-linecap="round" />
        <path d="M83 2 L90 4 L86 10" stroke="#FF9900" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" />
      </svg>
    </router-link>

    <!-- Amazon 经典白卡 -->
    <div class="w-full max-w-[390px] border border-[#DDD] rounded-[8px] p-6 bg-white">
      <h1 class="text-[26px] font-normal text-[#0F1111] mb-4">
        {{ isRegister ? (step === 1 ? '创建账户' : '选择您感兴趣的美妆品类') : '登录' }}
      </h1>

      <!-- 错误告警框 -->
      <div
        v-if="errorMsg"
        class="mb-4 p-3 rounded-[4px] border border-[#C40000] bg-[#FFF8F8] text-xs text-[#C40000] leading-relaxed"
      >
        <div class="font-bold mb-0.5">出现问题</div>
        <div>{{ errorMsg }}</div>
      </div>

      <!-- ============ 登录表单 ============ -->
      <form v-if="!isRegister" @submit.prevent="submitLogin" class="space-y-3.5">
        <div>
          <label class="block text-[13px] font-bold text-[#0F1111] mb-1">用户名</label>
          <input
            v-model.trim="loginForm.login_name"
            @input="loginTouched.login_name = true"
            @blur="loginTouched.login_name = true"
            type="text"
            autocomplete="username"
            placeholder="请输入 3~20 位字母、数字或下划线"
            class="w-full px-3 py-2 rounded-[3px] border text-[13px] outline-none transition"
            :class="inputBorder(loginTouched.login_name, loginErrors.login_name, loginForm.login_name)"
          />
          <div v-if="loginTouched.login_name && loginErrors.login_name" role="alert" class="text-[11px] text-[#C40000] mt-1">
            {{ loginErrors.login_name }}
          </div>
        </div>

        <div>
          <div class="flex items-center justify-between mb-1">
            <label class="text-[13px] font-bold text-[#0F1111]">密码</label>
            <button
              type="button"
              @click="showPwd = !showPwd"
              class="text-xs text-[#007185] hover:text-[#C7511F]"
            >
              {{ showPwd ? '隐藏密码' : '显示密码' }}
            </button>
          </div>
          <input
            v-model="loginForm.password"
            @input="loginTouched.password = true"
            @blur="loginTouched.password = true"
            :type="showPwd ? 'text' : 'password'"
            autocomplete="current-password"
            placeholder="请输入 6~64 位密码"
            class="w-full px-3 py-2 rounded-[3px] border text-[13px] outline-none transition"
            :class="inputBorder(loginTouched.password, loginErrors.password, loginForm.password)"
          />
          <div v-if="loginTouched.password && loginErrors.password" role="alert" class="text-[11px] text-[#C40000] mt-1">
            {{ loginErrors.password }}
          </div>
        </div>

        <button
          type="submit"
          :disabled="loading || !loginValid"
          class="amz-btn-yellow w-full py-2 rounded-[7px] text-[13px] font-medium disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {{ loading ? '正在登录…' : '登录' }}
        </button>

        <p class="text-[11px] text-[#565959] leading-relaxed">
          登录后您的打分与心愿单收藏将保存至个人账号，并在首页实时驱动个性化推荐。
        </p>
      </form>

      <!-- ============ 注册第 1 步 ============ -->
      <form v-else-if="step === 1" @submit.prevent="goStep2" class="space-y-3">
        <div>
          <div class="flex items-center justify-between mb-1">
            <label class="text-[13px] font-bold text-[#0F1111]">用户名</label>
            <span v-if="usernameStatus === 'checking'" class="text-[11px] text-[#565959]">检查中…</span>
            <span v-else-if="usernameStatus === 'ok'" class="text-[11px] text-[#067D62]">✓ 用户名可用</span>
            <span v-else-if="usernameStatus === 'taken'" class="text-[11px] text-[#C40000]">✕ 已被注册</span>
            <span v-else-if="usernameStatus === 'invalid'" class="text-[11px] text-[#C40000]">3~20位字母/数字/下划线</span>
          </div>
          <input
            v-model.trim="regForm.login_name"
            @input="onRegUsernameInput"
            @blur="regTouched.login_name = true; checkUsername()"
            type="text"
            autocomplete="username"
            placeholder="如 beauty_fan01（3~20位字母/数字/下划线）"
            class="w-full px-3 py-2 rounded-[3px] border text-[13px] outline-none transition"
            :class="inputBorder(regTouched.login_name, regErrors.login_name, regForm.login_name && usernameStatus === 'ok')"
          />
          <div v-if="regTouched.login_name && regErrors.login_name" role="alert" class="text-[11px] text-[#C40000] mt-1">
            {{ regErrors.login_name }}
          </div>
        </div>

        <div>
          <div class="flex items-center justify-between mb-1">
            <label class="text-[13px] font-bold text-[#0F1111]">
              展示昵称 <span class="text-[#565959] font-normal">（选填，≤20字）</span>
            </label>
            <span
              class="text-[11px]"
              :class="regForm.nickname.length > 20 ? 'text-[#C40000]' : 'text-[#565959]'"
            >
              {{ regForm.nickname.length }} / 20
            </span>
          </div>
          <input
            v-model.trim="regForm.nickname"
            @input="regTouched.nickname = true"
            @blur="regTouched.nickname = true"
            type="text"
            maxlength="25"
            placeholder="留空则默认显示用户名"
            class="w-full px-3 py-2 rounded-[3px] border text-[13px] outline-none transition"
            :class="regForm.nickname ? inputBorder(regTouched.nickname, regErrors.nickname, !regErrors.nickname) : 'border-[#888C8C] focus:border-[#007185] focus:ring-2 focus:ring-[#C8F3FA]'"
          />
          <div v-if="regTouched.nickname && regErrors.nickname" role="alert" class="text-[11px] text-[#C40000] mt-1">
            {{ regErrors.nickname }}
          </div>
        </div>

        <div>
          <div class="flex items-center justify-between mb-1">
            <label class="text-[13px] font-bold text-[#0F1111]">密码</label>
            <div class="flex items-center gap-2">
              <span v-if="pwdStrength.score > 0" class="text-[11px]" :class="pwdStrength.textClass">
                强度：{{ pwdStrength.label }}
              </span>
              <button
                type="button"
                @click="showPwd = !showPwd"
                class="text-xs text-[#007185] hover:text-[#C7511F]"
              >
                {{ showPwd ? '隐藏' : '显示' }}
              </button>
            </div>
          </div>
          <input
            v-model="regForm.password"
            @input="regTouched.password = true"
            @blur="regTouched.password = true"
            :type="showPwd ? 'text' : 'password'"
            autocomplete="new-password"
            placeholder="请输入 6~64 位密码"
            class="w-full px-3 py-2 rounded-[3px] border text-[13px] outline-none transition"
            :class="inputBorder(regTouched.password, regErrors.password, regForm.password && !regErrors.password)"
          />
          <div v-if="regForm.password" class="mt-1.5 grid grid-cols-3 gap-1">
            <div
              v-for="idx in 3"
              :key="'ps-' + idx"
              class="h-1 rounded-full"
              :class="idx <= pwdStrength.score ? pwdStrength.barClass : 'bg-[#E7E7E7]'"
            />
          </div>
          <div v-if="regTouched.password && regErrors.password" role="alert" class="text-[11px] text-[#C40000] mt-1">
            {{ regErrors.password }}
          </div>
        </div>

        <div>
          <label class="block text-[13px] font-bold text-[#0F1111] mb-1">再次输入密码</label>
          <input
            v-model="regForm.password2"
            @input="regTouched.password2 = true"
            @blur="regTouched.password2 = true"
            :type="showPwd ? 'text' : 'password'"
            autocomplete="new-password"
            placeholder="请再次确认密码"
            class="w-full px-3 py-2 rounded-[3px] border text-[13px] outline-none transition"
            :class="inputBorder(regTouched.password2, regErrors.password2, regForm.password2 && !regErrors.password2)"
          />
          <div v-if="regTouched.password2 && regErrors.password2" role="alert" class="text-[11px] text-[#C40000] mt-1">
            {{ regErrors.password2 }}
          </div>
          <div
            v-else-if="regForm.password2 && !regErrors.password2"
            class="text-[11px] text-[#067D62] mt-1"
          >
            ✓ 两次输入的密码一致
          </div>
        </div>

        <button
          type="submit"
          :disabled="!regStep1Valid"
          class="amz-btn-yellow w-full py-2 rounded-[7px] text-[13px] font-medium disabled:opacity-50 disabled:cursor-not-allowed"
        >
          继续：选择美妆兴趣偏好 ›
        </button>
      </form>

      <!-- ============ 注册第 2 步：兴趣冷启动引导 ============ -->
      <div v-else class="space-y-4">
        <p class="text-xs text-[#565959] leading-relaxed">
          选择 1~3 个您最关注的美妆品类（已选 <b>{{ regForm.prefs.length }} / 3</b>），我们将为您精准解决新用户冷启动推荐问题：
        </p>

        <div class="flex flex-wrap gap-2">
          <button
            v-for="cat in INTEREST_CATEGORIES"
            :key="'rc-' + cat"
            type="button"
            @click="togglePref(cat)"
            :disabled="!regForm.prefs.includes(cat) && regForm.prefs.length >= 3"
            class="px-3 py-1.5 rounded-full text-xs font-medium border transition disabled:opacity-40 disabled:cursor-not-allowed"
            :class="
              regForm.prefs.includes(cat)
                ? 'bg-[#232F3E] text-white border-[#232F3E]'
                : 'bg-[#F7F7F7] text-[#0F1111] border-[#D5D9D9] hover:border-[#FF9900]'
            "
          >
            {{ CATEGORY_EMOJI[cat] }} {{ cat }}
          </button>
        </div>

        <button
          type="button"
          @click="submitRegister(false)"
          :disabled="loading"
          class="amz-btn-yellow w-full py-2 rounded-[7px] text-[13px] font-medium disabled:opacity-60"
        >
          {{ loading ? '正在创建账户…' : '创建账户并生成专属推荐' }}
        </button>

        <div class="flex items-center justify-between text-xs pt-1">
          <button
            type="button"
            @click="step = 1; errorMsg = ''"
            class="text-[#007185] hover:text-[#C7511F] hover:underline"
          >
            ‹ 返回修改账号信息
          </button>
          <button
            type="button"
            @click="submitRegister(true)"
            :disabled="loading"
            class="text-[#565959] hover:text-[#0F1111] hover:underline"
          >
            跳过此步直接注册
          </button>
        </div>
      </div>

      <!-- 底部切换登录 / 注册 -->
      <div class="mt-5 pt-4 border-t border-[#E7E7E7] text-xs">
        <template v-if="!isRegister">
          <div class="text-center text-[#565959] mb-2">还没有智选美妆账号？</div>
          <router-link
            to="/auth/register"
            class="block w-full py-1.5 rounded-[7px] border border-[#D5D9D9] bg-[#F7F7F7] hover:bg-[#EAEDED] text-center font-medium text-[#0F1111]"
          >
            创建您的智选美妆账户
          </router-link>
        </template>
        <template v-else>
          <span class="text-[#565959]">已有账户？</span>
          <router-link to="/auth/login" class="text-[#007185] hover:text-[#C7511F] hover:underline font-medium">
            立即登录 ›
          </router-link>
        </template>
      </div>
    </div>

    <div class="mt-5 text-xs text-[#565959] flex items-center gap-4">
      <router-link to="/" class="text-[#007185] hover:text-[#C7511F] hover:underline">
        先不登录，返回美妆首页逛逛 ›
      </router-link>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api/client'
import {
  applyLoginSuccess,
  CATEGORY_EMOJI,
  INTEREST_CATEGORIES,
} from '../stores/appStore'

const route = useRoute()
const router = useRouter()

const isRegister = computed(() => route.meta.mode === 'register')
const step = ref(1)
const loading = ref(false)
const errorMsg = ref('')
const showPwd = ref(false)
const usernameStatus = ref('')
let checkTimer = null
let checkSeq = 0

const loginForm = reactive({ login_name: '', password: '' })
const loginTouched = reactive({ login_name: false, password: false })
const regForm = reactive({ login_name: '', nickname: '', password: '', password2: '', prefs: [] })
const regTouched = reactive({ login_name: false, nickname: false, password: false, password2: false })

watch(isRegister, () => {
  step.value = 1
  errorMsg.value = ''
  showPwd.value = false
  usernameStatus.value = ''
  loginTouched.login_name = false
  loginTouched.password = false
  regTouched.login_name = false
  regTouched.nickname = false
  regTouched.password = false
  regTouched.password2 = false
})

const USERNAME_RE = /^[A-Za-z0-9_]{3,20}$/

const loginErrors = computed(() => {
  const errs = { login_name: '', password: '' }
  const name = (loginForm.login_name || '').trim()
  if (!name) errs.login_name = '请输入用户名'
  else if (!USERNAME_RE.test(name)) errs.login_name = '用户名需为 3~20 位字母、数字或下划线'

  const pwd = loginForm.password || ''
  if (!pwd) errs.password = '请输入密码'
  else if (pwd.length < 6 || pwd.length > 64) errs.password = '密码长度需在 6~64 位之间'
  return errs
})

const loginValid = computed(
  () => !loginErrors.value.login_name && !loginErrors.value.password
)

const regErrors = computed(() => {
  const errs = { login_name: '', nickname: '', password: '', password2: '' }
  const name = (regForm.login_name || '').trim()
  if (!name) errs.login_name = '请输入用户名'
  else if (!USERNAME_RE.test(name)) errs.login_name = '用户名需为 3~20 位字母、数字或下划线'
  else if (usernameStatus.value === 'taken') errs.login_name = '该用户名已被注册，请换一个'

  const nick = (regForm.nickname || '').trim()
  if (nick.length > 20) errs.nickname = '昵称长度不能超过 20 个字符'

  const pwd = regForm.password || ''
  if (!pwd) errs.password = '请设置登录密码'
  else if (pwd.length < 6 || pwd.length > 64) errs.password = '密码长度需在 6~64 位之间'

  const pwd2 = regForm.password2 || ''
  if (!pwd2) errs.password2 = '请再次输入密码'
  else if (pwd2 !== pwd) errs.password2 = '两次输入的密码不一致'
  return errs
})

const regStep1Valid = computed(
  () =>
    !regErrors.value.login_name &&
    !regErrors.value.nickname &&
    !regErrors.value.password &&
    !regErrors.value.password2 &&
    usernameStatus.value !== 'taken' &&
    usernameStatus.value !== 'invalid'
)

function inputBorder(touched, err, isOk) {
  if (touched && err) return 'border-[#C40000] ring-1 ring-[#C40000]/20'
  if (isOk && !err) return 'border-[#067D62] ring-1 ring-[#067D62]/15'
  return 'border-[#888C8C] focus:border-[#007185] focus:ring-2 focus:ring-[#C8F3FA]'
}

const pwdStrength = computed(() => {
  const p = regForm.password || ''
  if (!p) return { score: 0, label: '', barClass: 'bg-[#E7E7E7]', textClass: 'text-[#565959]' }
  let s = 0
  if (p.length >= 6) s++
  if (p.length >= 10) s++
  if ((/[A-Za-z]/.test(p) && /\d/.test(p)) || /[^A-Za-z0-9]/.test(p)) s++
  const level = Math.min(3, Math.max(1, s))
  if (level === 1) return { score: 1, label: '弱', barClass: 'bg-[#C40000]', textClass: 'text-[#C40000]' }
  if (level === 2) return { score: 2, label: '中', barClass: 'bg-[#DE7921]', textClass: 'text-[#DE7921]' }
  return { score: 3, label: '强', barClass: 'bg-[#067D62]', textClass: 'text-[#067D62]' }
})

function onRegUsernameInput() {
  regTouched.login_name = true
  if (checkTimer) {
    clearTimeout(checkTimer)
    checkTimer = null
  }
  const name = (regForm.login_name || '').trim()
  if (!name) {
    usernameStatus.value = ''
    return
  }
  if (!USERNAME_RE.test(name)) {
    usernameStatus.value = 'invalid'
    return
  }
  usernameStatus.value = 'checking'
  checkTimer = setTimeout(() => {
    checkUsername()
  }, 300)
}

async function checkUsername() {
  if (checkTimer) {
    clearTimeout(checkTimer)
    checkTimer = null
  }
  const name = (regForm.login_name || '').trim()
  if (!name) {
    usernameStatus.value = ''
    return
  }
  if (!USERNAME_RE.test(name)) {
    usernameStatus.value = 'invalid'
    return
  }
  const seq = ++checkSeq
  usernameStatus.value = 'checking'
  try {
    const res = await api(`/api/auth/check-username?login_name=${encodeURIComponent(name)}`)
    if (seq !== checkSeq) return
    if (!res.valid) usernameStatus.value = 'invalid'
    else usernameStatus.value = res.available ? 'ok' : 'taken'
  } catch {
    if (seq === checkSeq) usernameStatus.value = ''
  }
}

onBeforeUnmount(() => {
  if (checkTimer) clearTimeout(checkTimer)
})

function togglePref(cat) {
  const idx = regForm.prefs.indexOf(cat)
  if (idx >= 0) {
    regForm.prefs.splice(idx, 1)
  } else if (regForm.prefs.length < 3) {
    regForm.prefs.push(cat)
  }
}

async function goStep2() {
  errorMsg.value = ''
  regTouched.login_name = true
  regTouched.nickname = true
  regTouched.password = true
  regTouched.password2 = true
  if (!regStep1Valid.value) return
  if (usernameStatus.value !== 'ok') {
    await checkUsername()
  }
  if (usernameStatus.value === 'taken') {
    errorMsg.value = '该用户名已被注册，请换一个'
    return
  }
  step.value = 2
}

async function submitLogin() {
  loginTouched.login_name = true
  loginTouched.password = true
  if (loading.value || !loginValid.value) return
  errorMsg.value = ''
  loading.value = true
  try {
    const res = await api('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({
        login_name: loginForm.login_name.trim(),
        password: loginForm.password,
      }),
    })
    applyLoginSuccess(res, `欢迎回来，${res.user.username}`)
    router.push('/')
  } catch (e) {
    errorMsg.value = e.message
  } finally {
    loading.value = false
  }
}

async function submitRegister(skipPrefs = false) {
  if (loading.value) return
  errorMsg.value = ''
  const prefs = skipPrefs ? [] : [...regForm.prefs]
  loading.value = true
  try {
    const res = await api('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({
        login_name: regForm.login_name.trim(),
        password: regForm.password,
        nickname: regForm.nickname.trim() || null,
        preferred_categories: prefs,
      }),
    })
    applyLoginSuccess(
      res,
      prefs.length ? '注册成功！已根据您的美妆偏好生成冷启动推荐' : '注册成功！已为您开启专属美妆体验'
    )
    router.push('/')
  } catch (e) {
    errorMsg.value = e.message
  } finally {
    loading.value = false
  }
}
</script>
