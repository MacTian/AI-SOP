<template>
  <div class="bg-white rounded-lg shadow-sm border overflow-hidden">
    <div class="p-4 border-b flex items-center justify-between">
      <h3 class="font-medium">{{ t('components.cameraFeed') }}</h3>
      <div class="flex items-center space-x-2">
        <select
          v-if="cameras.length > 0"
          v-model="selectedCamera"
          class="text-xs border rounded px-2 py-1 bg-white"
        >
          <option v-for="camera in cameras" :key="camera.id" :value="camera.id">
            {{ camera.label }}
          </option>
        </select>
        <span class="text-xs text-gray-500">{{ fps }} fps</span>
        <button
          @click="toggleStream"
          class="px-3 py-1 text-sm border rounded-md"
          :class="streaming ? 'border-red-300 text-red-600' : 'border-green-300 text-green-600'"
        >
          {{ streaming ? 'Pause' : 'Resume' }}
        </button>
      </div>
    </div>
    <div class="relative bg-black aspect-video flex items-center justify-center">
      <img
        v-if="streaming && streamUrl"
        ref="videoEl"
        :src="streamUrl"
        class="w-full h-full object-contain"
        @error="onError"
        @load="onFrame"
        alt="Camera stream"
      />
      <div v-else class="text-gray-400 text-sm">{{ t('components.streamPaused') }}</div>
      <div
        v-if="connectionError && streaming"
        class="absolute bottom-2 left-2 bg-red-600/80 text-white text-xs px-2 py-1 rounded"
      >
        Camera Disconnected
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import http from '../api/http'
import { useI18n } from '../i18n'
import { issueMediaTicket } from '../api/media'

const { t } = useI18n()
const cameras = ref([])
const selectedCamera = ref('')
const streaming = ref(true)
const connectionError = ref(false)
const fps = ref(0)
const videoEl = ref(null)
const streamTicket = ref('')

const streamUrl = computed(() => {
  if (!streamTicket.value) return ''
  const ticketQuery = `?ticket=${encodeURIComponent(streamTicket.value)}`
  if (selectedCamera.value) {
    return `/video/stream/${encodeURIComponent(selectedCamera.value)}${ticketQuery}`
  }
  return `/video/stream${ticketQuery}`
})

let frameCount = 0
let lastTime = Date.now()

async function loadCameras() {
  try {
    const { data } = await http.get('/video/cameras')
    cameras.value = data.mode === 'multi' ? (data.cameras || []) : []
    if (cameras.value.length > 0 && !selectedCamera.value) {
      selectedCamera.value = cameras.value[0].id
    }
    await refreshStreamTicket()
  } catch {
    cameras.value = []
  }
}

async function refreshStreamTicket() {
  try {
    streamTicket.value = await issueMediaTicket(
      'video_stream',
      selectedCamera.value || 'default',
    )
  } catch {
    streamTicket.value = ''
    connectionError.value = true
  }
}

function toggleStream() {
  streaming.value = !streaming.value
  connectionError.value = false
  if (streaming.value) refreshStreamTicket()
}

function onError() {
  connectionError.value = true
  refreshStreamTicket()
}

function onFrame() {
  connectionError.value = false
  frameCount++
  const now = Date.now()
  if (now - lastTime >= 1000) {
    fps.value = frameCount
    frameCount = 0
    lastTime = now
  }
}

watch(selectedCamera, () => {
  frameCount = 0
  fps.value = 0
  refreshStreamTicket()
})

onMounted(loadCameras)
</script>
