<template>
  <div class="min-h-screen flex items-center justify-center bg-gray-100">
    <div class="bg-white p-8 rounded-lg shadow-md w-96">
      <h1 class="text-xl font-semibold text-center mb-2">{{ t('password.title') }}</h1>
      <p class="text-sm text-gray-500 text-center mb-6">
        {{ t('password.subtitle') }}
      </p>
      <form @submit.prevent="handleSubmit">
        <input
          type="text"
          name="username"
          autocomplete="username"
          :value="auth.user?.username || 'admin'"
          class="sr-only"
          tabindex="-1"
          aria-hidden="true"
        />
        <div class="mb-4">
          <label class="block text-sm font-medium text-gray-700 mb-1">{{ t('password.current') }}</label>
          <input
            v-model="currentPassword"
            type="password"
            autocomplete="current-password"
            class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
            required
            autofocus
          />
        </div>
        <div class="mb-4">
          <label class="block text-sm font-medium text-gray-700 mb-1">{{ t('password.new') }}</label>
          <input
            v-model="newPassword"
            type="password"
            minlength="12"
            autocomplete="new-password"
            class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
            required
          />
        </div>
        <div class="mb-6">
          <label class="block text-sm font-medium text-gray-700 mb-1">{{ t('password.confirm') }}</label>
          <input
            v-model="confirmPassword"
            type="password"
            minlength="12"
            autocomplete="new-password"
            class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
            required
          />
        </div>
        <p v-if="error" class="text-red-500 text-sm mb-4">{{ error }}</p>
        <button
          type="submit"
          :disabled="loading"
          class="w-full bg-blue-600 text-white py-2 rounded-md hover:bg-blue-700 disabled:opacity-50"
        >
          {{ loading ? t('password.updating') : t('password.update') }}
        </button>
      </form>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { useI18n } from '../i18n'

const router = useRouter()
const auth = useAuthStore()
const { t } = useI18n()
const currentPassword = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const error = ref('')
const loading = ref(false)

async function handleSubmit() {
  error.value = ''
  if (newPassword.value !== confirmPassword.value) {
    error.value = t('password.mismatch')
    return
  }
  loading.value = true
  try {
    await auth.changePassword(currentPassword.value, newPassword.value)
    router.push('/login')
  } catch (e) {
    error.value = e.response?.data?.detail || t('password.failed')
  } finally {
    loading.value = false
  }
}
</script>
