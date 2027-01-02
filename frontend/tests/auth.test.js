import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

vi.mock('../src/api/http', () => ({
  default: {
    post: vi.fn(),
    get: vi.fn(),
  },
}))

import http from '../src/api/http'
import { useAuthStore } from '../src/stores/auth'

describe('auth store', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.clearAllMocks()
    setActivePinia(createPinia())
  })

  it('persists login token and password-change flag', async () => {
    http.post.mockResolvedValue({
      data: { access_token: 'jwt-1', must_change_password: true },
    })
    http.get.mockResolvedValue({
      data: { id: 1, username: 'admin', role: 'admin', must_change_password: true },
    })
    const auth = useAuthStore()
    await auth.login('admin', 'secret-password')

    expect(http.post).toHaveBeenCalledWith(
      '/api/auth/login',
      expect.any(URLSearchParams),
    )
    expect(auth.token).toBe('jwt-1')
    expect(auth.isLoggedIn).toBe(true)
    expect(auth.mustChangePassword).toBe(true)
    expect(auth.isAdmin).toBe(true)
    expect(localStorage.getItem('token')).toBe('jwt-1')
    expect(localStorage.getItem('password_change_required')).toBe('true')
  })

  it('clears local session on logout', async () => {
    localStorage.setItem('token', 'jwt-2')
    localStorage.setItem('password_change_required', 'true')
    const auth = useAuthStore()
    expect(auth.isLoggedIn).toBe(true)
    auth.logout()
    expect(auth.token).toBe('')
    expect(auth.mustChangePassword).toBe(false)
    expect(localStorage.getItem('token')).toBeNull()
    expect(localStorage.getItem('password_change_required')).toBeNull()
  })
})
