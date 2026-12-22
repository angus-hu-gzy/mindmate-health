const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api/v1'

export function getAuthToken() {
  return localStorage.getItem('mindmate_token') || ''
}

export function setAuthToken(token) {
  if (token) {
    localStorage.setItem('mindmate_token', token)
  } else {
    localStorage.removeItem('mindmate_token')
  }
}

export async function apiRequest(path, options = {}) {
  const token = getAuthToken()
  const headers = {
    ...(options.body instanceof FormData
      ? {}
      : { 'Content-Type': 'application/json' }),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {})
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers
  })

  if (!response.ok) {
    if (response.status === 401 && token && !path.startsWith('/auth/')) {
      setAuthToken('')
    }
    const errBody = await response.json().catch(() => ({}))
    let detail = `请求失败 (${response.status})`
    if (typeof errBody.detail === 'string' && errBody.detail) {
      detail = errBody.detail
    } else if (Array.isArray(errBody.detail) && errBody.detail.length) {
      const fieldNames = {
        username: '用户名',
        password: '密码',
        nickname: '昵称',
        title: '标题',
        duration_minutes: '时长'
      }
      detail = errBody.detail
        .map((item) => {
          const field = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : ''
          const label = fieldNames[field] || field
          const msg = item.msg || '格式不正确'
          return label ? `${label}：${msg}` : msg
        })
        .join('；')
    }
    throw new Error(detail)
  }

  if (response.status === 204) return null
  return response.json()
}

export async function apiFetchBlob(path, options = {}) {
  const token = getAuthToken()
  const headers = {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {})
  }
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers
  })
  if (!response.ok) {
    throw new Error(`语音合成失败 (${response.status})`)
  }
  return response.blob()
}
