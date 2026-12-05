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
    const errBody = await response.json().catch(() => ({}))
    const detail = errBody.detail || `请求失败 (${response.status})`
    throw new Error(detail)
  }

  if (response.status === 204) return null
  return response.json()
}
