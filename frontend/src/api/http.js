import axios from 'axios'
import router from '../router'

const http = axios.create()

// Request interceptor: attach JWT token
http.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Response interceptor: handle 401
http.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('token')
      localStorage.removeItem('password_change_required')
      window.dispatchEvent(new CustomEvent('auth-expired'))
      router.push('/login')
    }
    if (
      error.response?.status === 403
      && error.response?.data?.detail === 'Password change required'
    ) {
      localStorage.setItem('password_change_required', 'true')
      window.dispatchEvent(new CustomEvent('password-change-required'))
      router.push('/change-password')
    }
    return Promise.reject(error)
  }
)

export default http
