import axios from 'axios'

const api = axios.create({ baseURL: import.meta.env.VITE_API_URL || '', timeout: 60000 })

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('crm_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  (res) => res,
  (error) => {
    if (error.response?.status === 401 && !error.config.url.includes('/auth/login')) {
      localStorage.removeItem('crm_token')
      if (window.location.pathname !== '/login') window.location.assign('/login')
    }
    return Promise.reject(error)
  },
)

export function errorMessage(err, fallback = 'Something went wrong') {
  const detail = err?.response?.data?.detail
  if (!detail) return err?.message === 'Network Error' ? 'Cannot reach the server. Is the backend running?' : fallback
  if (typeof detail === 'string') return detail
  if (detail.message) return detail.message
  return fallback
}

export function downloadFile(url, filename) {
  return api.get(url, { responseType: 'blob' }).then((res) => {
    const link = document.createElement('a')
    link.href = URL.createObjectURL(res.data)
    link.download = filename
    link.click()
    URL.revokeObjectURL(link.href)
  })
}

export default api
