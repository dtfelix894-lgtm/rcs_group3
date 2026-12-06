export async function api(url, options = {}) {
  const token = localStorage.getItem('recsys_token')
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  }
  if (token && !headers.Authorization) {
    headers.Authorization = `Bearer ${token}`
  }

  const res = await fetch(url, { ...options, headers })
  if (!res.ok) {
    let msg = res.statusText
    try {
      const data = await res.json()
      msg = data.detail || msg
    } catch {
      // ignore json parse failure
    }
    const err = new Error(typeof msg === 'string' ? msg : JSON.stringify(msg))
    err.status = res.status
    throw err
  }
  return res.json()
}

export function apiSuggest(q, limit = 8) {
  const params = new URLSearchParams({ q: q || '', limit: String(limit) })
  return api(`/api/products/suggest?${params}`)
}

export function apiFacets(refresh = false) {
  return api(`/api/products/facets${refresh ? '?refresh=true' : ''}`)
}

export function apiBatchProducts(ids) {
  const list = Array.isArray(ids) ? ids.filter(Boolean).slice(0, 8) : []
  if (!list.length) return Promise.resolve({ items: [] })
  const params = new URLSearchParams({ ids: list.join(',') })
  return api(`/api/products/batch?${params}`)
}

export function apiRatingStats(itemId) {
  return api(`/api/products/${encodeURIComponent(itemId)}/rating-stats`)
}

export function apiSearchProducts(queryObj) {
  const params = new URLSearchParams()
  for (const [k, v] of Object.entries(queryObj || {})) {
    if (v !== undefined && v !== null && v !== '') {
      params.set(k, String(v))
    }
  }
  return api(`/api/products/search?${params}`)
}

export function apiGetCart() {
  return api('/api/cart')
}

export function apiPutCartItem(itemId, qty) {
  return api(`/api/cart/${encodeURIComponent(itemId)}`, {
    method: 'PUT',
    body: JSON.stringify({ qty }),
  })
}

export function apiSyncCart(items) {
  return api('/api/cart/sync', {
    method: 'POST',
    body: JSON.stringify({
      items: (items || []).map((it) => ({
        item_id: it.item_id,
        qty: Math.max(1, Math.min(99, Number(it.qty) || 1)),
      })),
    }),
  })
}

export function apiClearCart() {
  return api('/api/cart', { method: 'DELETE' })
}

export function apiGetAddresses() {
  return api('/api/addresses')
}

export function apiCreateAddress(payload) {
  return api('/api/addresses', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function apiUpdateAddress(addrId, payload) {
  return api(`/api/addresses/${encodeURIComponent(addrId)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  })
}

export function apiDeleteAddress(addrId) {
  return api(`/api/addresses/${encodeURIComponent(addrId)}`, {
    method: 'DELETE',
  })
}

export function apiCreateOrder(payload) {
  return api('/api/orders', {
    method: 'POST',
    body: JSON.stringify(payload || {}),
  })
}

export function apiGetOrders() {
  return api('/api/orders')
}

export function apiUpdateProfile(nickname) {
  return api('/api/auth/profile', {
    method: 'PUT',
    body: JSON.stringify({ nickname }),
  })
}

export function apiUpdatePassword(oldPassword, newPassword) {
  return api('/api/auth/password', {
    method: 'PUT',
    body: JSON.stringify({ old_password: oldPassword, new_password: newPassword }),
  })
}

export function apiDeleteAccount() {
  return api('/api/auth/me', { method: 'DELETE' })
}

// v3.0 隐式多行为事件流与意图分析 API
export function apiReportBehavior(payload) {
  return api('/api/behaviors', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function apiReportBehaviorBeacon(payload) {
  const bodyStr = JSON.stringify({ events: [payload] })
  const token = localStorage.getItem('recsys_token')
  // 已登录态使用 keepalive fetch 保留 Authorization 头；非登录体验账号优先使用 sendBeacon
  if (!token && typeof navigator !== 'undefined' && typeof navigator.sendBeacon === 'function') {
    try {
      const blob = new Blob([bodyStr], { type: 'text/plain;charset=UTF-8' })
      if (navigator.sendBeacon('/api/behaviors/batch', blob)) return
    } catch {
      // fallback to keepalive fetch
    }
  }
  const headers = { 'Content-Type': 'application/json' }
  if (token) headers.Authorization = `Bearer ${token}`
  fetch('/api/behaviors/batch', {
    method: 'POST',
    headers,
    body: bodyStr,
    keepalive: true,
  }).catch(() => {})
}

export function apiUndoDislike(itemId, userId) {
  const params = new URLSearchParams()
  if (userId) params.set('user_id', userId)
  return api(`/api/behaviors/dislike/${encodeURIComponent(itemId)}?${params}`, {
    method: 'DELETE',
  })
}

export function apiUserBehaviorSummary(userId, days = 30) {
  return api(`/api/users/${encodeURIComponent(userId)}/behavior-summary?days=${encodeURIComponent(days)}`)
}
