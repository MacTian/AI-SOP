<template>
  <div class="space-y-6">
    <div class="flex items-center justify-between">
      <h2 class="text-xl font-semibold">{{ t('history.title') }}</h2>
      <div class="flex items-center space-x-3">
        <select v-model="selectedSop" class="text-sm border rounded px-2 py-1">
          <option value="">{{ t('history.allSops') }}</option>
          <option v-for="sop in store.sopList" :key="sop.sop_id" :value="sop.sop_id">
            {{ sop.name }}
          </option>
        </select>
        <label class="flex items-center space-x-1 text-sm text-gray-600">
          <input type="checkbox" v-model="autoRefresh" class="rounded" />
          <span>{{ t('history.autoRefresh') }}</span>
        </label>
        <button @click="fetchRecords" class="text-sm text-blue-600 hover:underline">
          {{ t('history.refresh') }}
        </button>
        <button @click="exportCsv" class="text-sm text-green-600 hover:underline">
          {{ t('history.export') }}
        </button>
      </div>
    </div>

    <div
      v-if="fetchError"
      role="alert"
      class="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
    >
      {{ t('history.loadError') }} {{ fetchError }}
    </div>

    <div class="bg-white rounded-lg shadow-sm border">
      <div class="p-4 border-b">
        <h3 class="font-medium">
          {{ t('history.records') }}
          <span class="text-gray-400 font-normal text-sm">
            ({{ records.length ? offset + 1 : 0 }}–{{ offset + records.length }} of {{ total }})
          </span>
        </h3>
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="bg-gray-50">
            <tr>
              <th class="px-4 py-2 text-left font-medium text-gray-600">{{ t('history.time') }}</th>
              <th class="px-4 py-2 text-left font-medium text-gray-600">{{ t('history.sop') }}</th>
              <th class="px-4 py-2 text-left font-medium text-gray-600">{{ t('history.step') }}</th>
              <th class="px-4 py-2 text-left font-medium text-gray-600">{{ t('history.status') }}</th>
              <th class="px-4 py-2 text-left font-medium text-gray-600">{{ t('history.confidence') }}</th>
              <th class="px-4 py-2 text-left font-medium text-gray-600">{{ t('history.screenshot') }}</th>
            </tr>
          </thead>
          <tbody class="divide-y">
            <tr v-for="r in records" :key="r.id" class="hover:bg-gray-50">
              <td class="px-4 py-2 text-gray-500">{{ formatTime(r.timestamp) }}</td>
              <td class="px-4 py-2">{{ r.sop_id }}</td>
              <td class="px-4 py-2">{{ r.step_name }}</td>
              <td class="px-4 py-2">
                <span
                  class="px-2 py-0.5 rounded-full text-xs font-medium"
                  :class="statusClass(r.status)"
                >
                  {{ r.status }}
                </span>
              </td>
              <td class="px-4 py-2">{{ (r.confidence * 100).toFixed(1) }}%</td>
              <td class="px-4 py-2">
                <button
                  v-if="r.screenshot_path"
                  @click="previewScreenshot(r.screenshot_path)"
                  class="text-blue-600 hover:underline text-xs"
                >
                  {{ t('history.view') }}
                </button>
                <span v-else class="text-gray-300 text-xs">-</span>
              </td>
            </tr>
            <tr v-if="records.length === 0 && !fetchError">
              <td colspan="6" class="px-4 py-8 text-center text-gray-400">
                {{ t('history.empty') }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="flex items-center justify-between border-t px-4 py-3 text-sm">
        <button
          type="button"
          class="rounded border px-3 py-1 disabled:cursor-not-allowed disabled:opacity-40"
          :disabled="offset === 0"
          @click="changePage(-1)"
        >
          {{ t('history.previous') }}
        </button>
        <span class="text-xs text-gray-500">{{ t('history.pageSize') }} {{ limit }}</span>
        <button
          type="button"
          class="rounded border px-3 py-1 disabled:cursor-not-allowed disabled:opacity-40"
          :disabled="offset + records.length >= total"
          @click="changePage(1)"
        >
          {{ t('history.next') }}
        </button>
      </div>
    </div>

    <!-- Screenshot preview modal -->
    <div
      v-if="previewUrl"
      class="fixed inset-0 bg-black bg-opacity-75 flex items-center justify-center z-50"
      @click.self="closePreview"
    >
      <div class="relative max-w-4xl max-h-[90vh]">
        <button
          @click="closePreview"
          class="absolute -top-3 -right-3 bg-white rounded-full w-8 h-8 flex items-center justify-center shadow-lg text-gray-600 hover:text-gray-900 z-10"
        >
          &times;
        </button>
        <img :src="previewUrl" class="max-w-full max-h-[85vh] rounded-lg shadow-2xl" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, onMounted, onUnmounted } from 'vue'
import http from '../api/http'
import { useMonitorStore } from '../stores/monitor'
import { useI18n } from '../i18n'

const store = useMonitorStore()
const { t } = useI18n()
const records = ref([])
const total = ref(0)
const offset = ref(0)
const limit = 100
const selectedSop = ref('')
const autoRefresh = ref(true)
const previewUrl = ref(null)
const fetchError = ref('')
let refreshTimer = null

async function fetchRecords() {
  try {
    const params = { limit, offset: offset.value }
    if (selectedSop.value) params.sop_id = selectedSop.value
    const { data } = await http.get('/api/monitor/records', { params })
    records.value = data.records || []
    total.value = data.total ?? records.value.length
    // If retention removed rows while viewing a later page, fall back.
    if (records.value.length === 0 && offset.value > 0 && total.value > 0) {
      offset.value = Math.max(0, Math.floor((total.value - 1) / limit) * limit)
      return fetchRecords()
    }
    fetchError.value = ''
  } catch (error) {
    fetchError.value = error.response?.data?.detail || error.message
  }
}

function changePage(direction) {
  const next = offset.value + direction * limit
  if (next < 0) return
  offset.value = next
  fetchRecords()
}

function startAutoRefresh() {
  stopAutoRefresh()
  if (autoRefresh.value) {
    refreshTimer = setInterval(fetchRecords, 5000)
  }
}

function stopAutoRefresh() {
  if (refreshTimer) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }
}

function formatTime(ts) {
  if (!ts) return '-'
  return new Date(ts).toLocaleString()
}

function statusClass(status) {
  const map = {
    detected: 'bg-blue-100 text-blue-700',
    completed: 'bg-green-100 text-green-700',
    skipped: 'bg-yellow-100 text-yellow-700',
    error: 'bg-red-100 text-red-700',
    timeout: 'bg-orange-100 text-orange-700',
  }
  return map[status] || 'bg-gray-100 text-gray-700'
}

function closePreview() {
  if (previewUrl.value?.startsWith('blob:')) {
    URL.revokeObjectURL(previewUrl.value)
  }
  previewUrl.value = null
}

async function previewScreenshot(path) {
  // path is absolute like /home/mac/sop-monitor/screenshots/xxx.jpg
  // Extract filename for the API endpoint (served by backend/api/video.py)
  const filename = path.split(/[\\/]/).pop()
  try {
    const { data } = await http.get(`/screenshots/${encodeURIComponent(filename)}`, {
      responseType: 'blob',
    })
    closePreview()
    previewUrl.value = URL.createObjectURL(data)
  } catch {
    closePreview()
  }
}

async function exportCsv() {
  const params = new URLSearchParams()
  if (selectedSop.value) params.set('sop_id', selectedSop.value)
  try {
    const { data } = await http.get('/api/monitor/records/export', {
      params: Object.fromEntries(params),
      responseType: 'blob',
    })
    const url = URL.createObjectURL(data)
    const link = document.createElement('a')
    link.href = url
    link.download = 'operation_records.csv'
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
  } catch {
    // The shared HTTP interceptor handles authentication failures.
  }
}

watch(selectedSop, () => {
  offset.value = 0
  fetchRecords()
})
watch(autoRefresh, (val) => val ? startAutoRefresh() : stopAutoRefresh())

onMounted(() => {
  store.fetchSopList()
  fetchRecords()
  startAutoRefresh()
})
onUnmounted(() => {
  stopAutoRefresh()
  closePreview()
})
</script>
