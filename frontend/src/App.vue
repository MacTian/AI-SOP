<template>
  <div class="min-h-screen overflow-x-hidden bg-gray-50">
    <!-- Navigation -->
    <nav v-if="auth.isLoggedIn && !auth.mustChangePassword" class="bg-white shadow-sm border-b">
      <div class="max-w-7xl mx-auto px-4">
        <div class="flex min-h-14 items-center justify-between gap-4">
          <div class="flex min-w-0 items-center gap-4">
            <h1 class="whitespace-nowrap text-base font-semibold text-gray-800 sm:text-lg">
              AI SOP Monitor
            </h1>
            <div class="hidden items-center space-x-1 lg:flex">
            <router-link
              v-for="link in navLinks"
              :key="link.path"
              :to="link.path"
              class="px-3 py-1.5 text-sm rounded-md"
              :class="$route.path === link.path
                ? 'bg-blue-100 text-blue-700'
                : 'text-gray-600 hover:bg-gray-100'"
            >
              {{ link.label }}
            </router-link>
            </div>
          </div>
          <div class="hidden items-center space-x-3 lg:flex">
            <span
              class="inline-block w-2 h-2 rounded-full"
              :class="wsConnected ? 'bg-green-500' : 'bg-red-500'"
            ></span>
            <span class="text-xs text-gray-500">
              {{ wsConnected ? t('nav.connected') : t('nav.disconnected') }}
            </span>
            <span class="text-sm text-gray-600">{{ auth.user?.username }}</span>
            <button
              type="button"
              class="text-xs text-gray-500 hover:text-blue-600"
              @click="toggleLocale"
            >
              {{ t('nav.language') }}
            </button>
            <button @click="handleLogout"
              class="text-sm text-gray-500 hover:text-red-600">
              {{ t('nav.logout') }}
            </button>
          </div>
          <button
            type="button"
            class="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-md text-gray-600 hover:bg-gray-100 lg:hidden"
            :aria-expanded="mobileMenuOpen"
            :aria-label="t('nav.toggle')"
            @click="mobileMenuOpen = !mobileMenuOpen"
          >
            <span class="flex w-5 flex-col gap-1">
              <span class="h-0.5 w-5 rounded bg-current"></span>
              <span class="h-0.5 w-5 rounded bg-current"></span>
              <span class="h-0.5 w-5 rounded bg-current"></span>
            </span>
          </button>
        </div>

        <div v-if="mobileMenuOpen" class="border-t py-3 lg:hidden">
          <div class="grid grid-cols-2 gap-2">
            <router-link
              v-for="link in navLinks"
              :key="link.path"
              :to="link.path"
              class="rounded-md px-3 py-2 text-sm"
              :class="$route.path === link.path
                ? 'bg-blue-100 text-blue-700'
                : 'text-gray-600 hover:bg-gray-100'"
            >
              {{ link.label }}
            </router-link>
          </div>
          <div class="mt-3 flex items-center justify-between border-t pt-3">
            <div class="flex min-w-0 items-center gap-2">
              <span
                class="inline-block h-2 w-2 shrink-0 rounded-full"
                :class="wsConnected ? 'bg-green-500' : 'bg-red-500'"
              ></span>
              <span class="text-xs text-gray-500">
                {{ wsConnected ? t('nav.connected') : t('nav.disconnected') }}
              </span>
              <span class="truncate text-sm text-gray-600">{{ auth.user?.username }}</span>
            </div>
            <div class="flex shrink-0 items-center gap-3">
              <button type="button" class="text-xs text-gray-500" @click="toggleLocale">
                {{ t('nav.language') }}
              </button>
              <button @click="handleLogout"
                class="shrink-0 text-sm text-gray-500 hover:text-red-600">
                {{ t('nav.logout') }}
              </button>
            </div>
          </div>
        </div>
      </div>
    </nav>

    <!-- Main content -->
    <main :class="auth.isLoggedIn ? 'max-w-7xl mx-auto px-4 py-6' : ''">
      <router-view />
    </main>

    <!-- Global toast notifications -->
    <AlertToast v-if="auth.isLoggedIn" />
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useMonitorStore } from './stores/monitor'
import { useAuthStore } from './stores/auth'
import AlertToast from './components/AlertToast.vue'
import { useWebSocket } from './composables/useWebSocket'
import { useI18n } from './i18n'

const router = useRouter()
const route = useRoute()
const store = useMonitorStore()
const auth = useAuthStore()
const { t, toggleLocale } = useI18n()
const wsConnected = computed(() => store.wsConnected)
const mobileMenuOpen = ref(false)
const { data: wsMessage, connected, reconnect, disconnect } = useWebSocket()

const navLinks = computed(() => {
  const links = [
    { path: '/', label: t('nav.dashboard') },
    { path: '/training', label: t('nav.training') },
    { path: '/labeling', label: t('nav.labeling') },
    { path: '/model-training', label: t('nav.modelTraining') },
    { path: '/sop-editor', label: t('nav.sopEditor') },
    { path: '/history', label: t('nav.history') },
  ]
  if (auth.isAdmin) {
    links.push({ path: '/admin', label: t('nav.admin') })
  }
  return links
})

onMounted(() => {
  window.addEventListener('auth-expired', handleAuthExpired)
  window.addEventListener('password-change-required', handlePasswordRequired)
  if (auth.isLoggedIn) {
    auth.fetchUser()
    reconnect()
  }
})

onUnmounted(() => {
  window.removeEventListener('auth-expired', handleAuthExpired)
  window.removeEventListener('password-change-required', handlePasswordRequired)
  disconnect()
})

watch(connected, (value) => store.setWsConnected(value), { immediate: true })
watch(wsMessage, (msg) => {
  if (msg) store.handleWsMessage(msg)
})
watch(() => auth.isLoggedIn, (loggedIn) => {
  if (loggedIn) {
    reconnect()
  } else {
    disconnect()
    store.setWsConnected(false)
  }
})

watch(() => route.fullPath, () => {
  mobileMenuOpen.value = false
})

function handleLogout() {
  disconnect()
  auth.logout()
  router.push('/login')
}

function handleAuthExpired() {
  auth.logout()
}

function handlePasswordRequired() {
  auth.mustChangePassword = true
}
</script>
