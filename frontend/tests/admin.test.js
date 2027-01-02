import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../src/api/http', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}))

import http from '../src/api/http'
import Admin from '../src/views/Admin.vue'

function mockRoutes() {
  http.get.mockImplementation((url) => {
    if (url === '/api/auth/users') {
      return Promise.resolve({
        data: {
          users: [
            { id: 1, username: 'admin', role: 'admin', is_active: true },
          ],
        },
      })
    }
    if (url === '/api/audit/') {
      return Promise.resolve({
        data: {
          events: [
            {
              id: 1,
              actor: 'admin',
              action: 'auth.login',
              target: 'admin',
              occurred_at: '2026-12-24T00:00:00Z',
            },
          ],
        },
      })
    }
    if (url === '/api/maintenance/status') {
      return Promise.resolve({
        data: {
          retention: {
            enabled: true,
            record_retention_days: 90,
            screenshot_retention_days: 30,
          },
          storage: { paths: [], warnings: [] },
        },
      })
    }
    if (url === '/api/alerts/rules') {
      return Promise.resolve({ data: { rules: [] } })
    }
    if (url === '/api/bindings/') {
      return Promise.resolve({ data: { bindings: [] } })
    }
    if (url === '/api/integrations/acks') {
      return Promise.resolve({ data: { acks: [] } })
    }
    if (url === '/api/integrations/dead-letters') {
      return Promise.resolve({ data: { dead_letters: [] } })
    }
    return Promise.resolve({ data: {} })
  })
}

describe('Admin view', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('locale', 'en')
  })

  it('loads users and switches tabs to audit and maintenance', async () => {
    mockRoutes()
    const wrapper = mount(Admin)
    await flushPromises()

    expect(wrapper.text()).toContain('Create User')
    expect(wrapper.text()).toContain('admin')

    const auditButton = wrapper.findAll('button').find((b) => b.text() === 'Audit')
    await auditButton.trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('auth.login')
    expect(wrapper.text()).toContain('Verify hash chain')

    const maintenanceButton = wrapper
      .findAll('button')
      .find((b) => b.text() === 'Maintenance')
    await maintenanceButton.trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Retention enabled')
    expect(wrapper.text()).toContain('Run cleanup now')
  })

  it('creates a user and refreshes the list', async () => {
    mockRoutes()
    http.post.mockResolvedValue({ data: { id: 2 } })
    const wrapper = mount(Admin)
    await flushPromises()

    const inputs = wrapper.findAll('input')
    await inputs[0].setValue('operator1')
    await inputs[1].setValue('Strong-Password-42')
    const create = wrapper.findAll('button').find((b) => b.text() === 'Create')
    await create.trigger('click')
    await flushPromises()

    expect(http.post).toHaveBeenCalledWith('/api/auth/users', {
      username: 'operator1',
      password: 'Strong-Password-42',
      role: 'operator',
    })
    expect(wrapper.text()).toContain('User created')
  })
})
