<template>
  <div class="bg-white rounded-lg shadow-sm border overflow-hidden">
    <div class="p-4 border-b flex items-center justify-between">
      <h3 class="font-medium">Camera Feed</h3>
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
        v-if="streaming"
        ref="videoEl"
        :src="streamUrl"
        class="w-full h-full object-contain"
        @error="onError"
        @load="onFrame"
        alt="Camera stream"
      />
      <div v-else class="text-gray-400 text-sm">Stream paused</div>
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
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const cameras = ref([])
const selectedCamera = ref('')
const streaming = ref(true)
const connectionError = ref(false)
const fps = ref(0)
const videoEl = ref(null)

const streamUrl = computed(() => {
  const tokenQuery = auth.token
    ? `?token=${encodeURIComponent(auth.token)}`
    : ''
  if (selectedCamera.value) {
    return `/video/stream/${encodeURIComponent(selectedCamera.value)}${tokenQuery}`
  }
  return `/video/stream${tokenQuery}`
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
  } catch {
    cameras.value = []
  }
}

function toggleStream() {
  streaming.value = !streaming.value
  connectionError.value = false
}

function onError() {
  connectionError.value = true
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
})

onMounted(loadCameras)
</script>
