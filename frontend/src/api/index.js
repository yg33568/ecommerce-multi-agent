import axios from 'axios'

const api = axios.create({
  baseURL: 'http://127.0.0.1:8001/api',
  timeout: 120000,
  headers: { 'Content-Type': 'application/json' },
})

// Auth interceptor
api.interceptors.request.use(config => {
  const token = localStorage.getItem('token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  res => res,
  err => {
    if (err.response?.status === 401) {
      localStorage.removeItem('token')
      window.location.href = '/login'
    }
    return Promise.reject(err)
  }
)

// ---- User ----
export const login = (username, password) =>
  api.post('/auth/login', { username, password })

// ---- Chat ----
export const chat = (message) =>
  api.post('/chat', { message })

// ---- Upload ----
export const uploadFile = (file, summarize = true) => {
  const form = new FormData()
  form.append('file', file)
  form.append('summarize', summarize)
  return api.post('/upload', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 60000,
  })
}

// ---- Status ----
export const getAgentsStatus = () =>
  api.get('/agents/status')

// ---- Health ----
export const healthCheck = () =>
  api.get('/health')

export default api
