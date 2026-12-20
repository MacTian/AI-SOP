import { ref, onUnmounted } from 'vue'
import { issueMediaTicket } from '../api/media'

// One authenticated WebSocket owned by the app shell (not an individual view).
export function useWebSocket(url) {
  const data = ref(null)
  const connected = ref(false)
  let ws = null
  let reconnectTimer = null
  let retryDelay = 1000
  let retryCount = 0
  const MAX_RETRIES = 10
  let stopped = true

  function clearReconnect() {
    if (reconnectTimer) {
      clearTimeout(reconnectTimer)
      reconnectTimer = null
    }
  }

  function closeSocket() {
    if (ws) {
      ws.onopen = null
      ws.onmessage = null
      ws.onclose = null
      ws.onerror = null
      try { ws.close() } catch { /* already closed */ }
      ws = null
    }
    connected.value = false
  }

  async function connect() {
    if (stopped) return

    const token = localStorage.getItem('token')
    if (!token) return

    clearReconnect()
    let ticket
    try {
      ticket = await issueMediaTicket('websocket', 'ws')
    } catch (err) {
      console.error('WebSocket ticket request failed:', err)
      if (!stopped && retryCount < MAX_RETRIES) {
        retryCount++
        reconnectTimer = setTimeout(connect, retryDelay)
        retryDelay = Math.min(retryDelay * 2, 30000)
      }
      return
    }
    if (stopped) return

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const baseUrl = url || `${protocol}//${window.location.host}/ws`
    const wsUrl = `${baseUrl}?ticket=${encodeURIComponent(ticket)}`

    ws = new WebSocket(wsUrl)

    ws.onopen = () => {
      connected.value = true
      retryDelay = 1000
      retryCount = 0
    }

    ws.onmessage = (event) => {
      try {
        data.value = JSON.parse(event.data)
      } catch {
        data.value = event.data
      }
    }

    ws.onclose = (event) => {
      connected.value = false
      ws = null
      if (stopped || event.code === 4001) return
      if (retryCount < MAX_RETRIES) {
        retryCount++
        reconnectTimer = setTimeout(connect, retryDelay)
        retryDelay = Math.min(retryDelay * 2, 30000)
      }
    }

    ws.onerror = () => {
      if (ws) ws.close()
    }
  }

  function disconnect() {
    stopped = true
    clearReconnect()
    closeSocket()
    retryCount = 0
    retryDelay = 1000
  }

  function reconnect() {
    disconnect()
    stopped = false
    connect()
  }

  function send(message) {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(typeof message === 'string' ? message : JSON.stringify(message))
    }
  }

  onUnmounted(disconnect)

  return { data, connected, connect, reconnect, disconnect, send }
}
