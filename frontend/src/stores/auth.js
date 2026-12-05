import { defineStore } from 'pinia'
import http from '../api/http'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: localStorage.getItem('token') || '',
    user: null,
    mustChangePassword:
      localStorage.getItem('password_change_required') === 'true',
  }),
  getters: {
    isLoggedIn: (state) => !!state.token,
    isAdmin: (state) => state.user?.role === 'admin',
  },
  actions: {
    async login(username, password) {
      const params = new URLSearchParams()
      params.append('username', username)
      params.append('password', password)
      const { data } = await http.post('/api/auth/login', params)
      this.token = data.access_token
      this.mustChangePassword = !!data.must_change_password
      localStorage.setItem('token', data.access_token)
      localStorage.setItem(
        'password_change_required',
        String(this.mustChangePassword),
      )
      await this.fetchUser()
    },
    async fetchUser() {
      try {
        const { data } = await http.get('/api/auth/me')
        this.user = data
        this.mustChangePassword = !!data.must_change_password
        localStorage.setItem(
          'password_change_required',
          String(this.mustChangePassword),
        )
      } catch {
        this.logout()
      }
    },
    logout() {
      this.token = ''
      this.user = null
      this.mustChangePassword = false
      localStorage.removeItem('token')
      localStorage.removeItem('password_change_required')
    },
    async changePassword(currentPassword, newPassword) {
      await http.post('/api/auth/change-password', {
        current_password: currentPassword,
        new_password: newPassword,
      })
      this.mustChangePassword = false
      localStorage.removeItem('password_change_required')
      await this.fetchUser()
    },
  },
})
