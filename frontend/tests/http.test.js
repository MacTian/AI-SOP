import { beforeEach, describe, expect, it, vi } from 'vitest'

const { push } = vi.hoisted(() => ({ push: vi.fn() }))
vi.mock('../src/router', () => ({ default: { push } }))

import http from '../src/api/http'

describe('http auth interceptor', () => {
  beforeEach(() => {
    localStorage.clear()
    push.mockClear()
  })

  it('clears token and redirects on 401', async () => {
    localStorage.setItem('token', 'jwt')
    const expired = vi.fn()
    window.addEventListener('auth-expired', expired)
    const handler = http.interceptors.response.handlers[0]
    await expect(
      handler.rejected({ response: { status: 401, data: {} } }),
    ).rejects.toBeTruthy()
    expect(localStorage.getItem('token')).toBeNull()
    expect(expired).toHaveBeenCalledTimes(1)
    expect(push).toHaveBeenCalledWith('/login')
    window.removeEventListener('auth-expired', expired)
  })
})
