import { afterEach, describe, expect, it } from 'vitest'
import { locale, setLocale, t } from '../src/i18n.js'

describe('i18n', () => {
  afterEach(() => {
    setLocale('en')
  })

  it('falls back to English for unknown keys', () => {
    setLocale('en')
    expect(t('nav.dashboard')).toBe('Dashboard')
    expect(t('missing.key')).toBe('missing.key')
  })

  it('switches to Chinese and persists the locale', () => {
    setLocale('zh')
    expect(locale.value).toBe('zh')
    expect(t('nav.dashboard')).toBe('监控看板')
    expect(t('admin.title')).toBe('系统管理')
    expect(localStorage.getItem('locale')).toBe('zh')
  })

  it('interpolates variables', () => {
    setLocale('en')
    expect(t('nav.admin', {})).toBe('Admin')
  })
})
