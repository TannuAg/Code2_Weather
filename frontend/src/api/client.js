const API_BASE_URL = import.meta.env.VITE_API_BASE_URL
const TOKEN_KEY = 'wc_token'

export function getToken() {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY)
}

export class ApiError extends Error {
  constructor(code, message, status, details) {
    super(message)
    this.code = code
    this.status = status
    this.details = details
  }
}

async function request(path, { method = 'GET', body, auth = true } = {}) {
  const headers = { 'Content-Type': 'application/json' }
  if (auth) {
    const token = getToken()
    if (token) headers.Authorization = `Bearer ${token}`
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })

  const isJson = response.headers.get('content-type')?.includes('application/json')
  const data = isJson ? await response.json() : null

  if (!response.ok) {
    const err = data?.error ?? {}
    throw new ApiError(
      err.code ?? 'UNKNOWN_ERROR',
      err.message ?? 'Something went wrong. Please try again.',
      response.status,
      err.details,
    )
  }

  return data
}

export function register(email, password) {
  return request('/auth/register', { method: 'POST', body: { email, password }, auth: false })
}

export function login(email, password) {
  return request('/auth/login', { method: 'POST', body: { email, password }, auth: false })
}

export function getMe() {
  return request('/api/me')
}

export function postQuery(question) {
  return request('/api/query', { method: 'POST', body: { question } })
}

export function getHistory({ limit = 10, offset = 0 } = {}) {
  return request(`/api/history?limit=${limit}&offset=${offset}`)
}
