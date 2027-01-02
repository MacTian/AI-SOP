<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h2 class="text-xl font-semibold">{{ t('admin.title') }}</h2>
      <div class="flex flex-wrap gap-2">
        <button
          v-for="tab in tabs"
          :key="tab.id"
          type="button"
          class="rounded-md px-3 py-1.5 text-sm"
          :class="activeTab === tab.id
            ? 'bg-blue-600 text-white'
            : 'border bg-white text-gray-600 hover:bg-gray-50'"
          @click="switchTab(tab.id)"
        >
          {{ t(tab.labelKey) }}
        </button>
      </div>
    </div>

    <div
      v-if="error"
      role="alert"
      class="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
    >
      {{ error }}
    </div>
    <div
      v-if="notice"
      role="status"
      class="rounded-md border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-700"
    >
      {{ notice }}
    </div>

    <!-- Users -->
    <section v-if="activeTab === 'users'" class="space-y-4">
      <div class="rounded-lg border bg-white p-4">
        <h3 class="mb-3 font-medium">Create User</h3>
        <div class="grid gap-3 sm:grid-cols-4">
          <input v-model="userForm.username" placeholder="Username" class="rounded border px-3 py-2 text-sm" />
          <input v-model="userForm.password" type="password" placeholder="Initial password (12+ chars)" class="rounded border px-3 py-2 text-sm" />
          <select v-model="userForm.role" class="rounded border px-3 py-2 text-sm">
            <option value="operator">operator</option>
            <option value="viewer">viewer</option>
            <option value="admin">admin</option>
          </select>
          <button type="button" class="rounded bg-blue-600 px-3 py-2 text-sm text-white hover:bg-blue-700" @click="createUser">
            Create
          </button>
        </div>
      </div>
      <div class="overflow-x-auto rounded-lg border bg-white">
        <table class="w-full text-sm">
          <thead class="bg-gray-50">
            <tr>
              <th class="px-4 py-2 text-left font-medium text-gray-600">User</th>
              <th class="px-4 py-2 text-left font-medium text-gray-600">Role</th>
              <th class="px-4 py-2 text-left font-medium text-gray-600">Active</th>
              <th class="px-4 py-2 text-left font-medium text-gray-600">Actions</th>
            </tr>
          </thead>
          <tbody class="divide-y">
            <tr v-for="user in users" :key="user.id">
              <td class="px-4 py-2">{{ user.username }}</td>
              <td class="px-4 py-2">
                <select :value="user.role" class="rounded border px-2 py-1 text-xs" @change="updateUser(user, { role: $event.target.value })">
                  <option value="admin">admin</option>
                  <option value="operator">operator</option>
                  <option value="viewer">viewer</option>
                </select>
              </td>
              <td class="px-4 py-2">{{ user.is_active ? 'yes' : 'no' }}</td>
              <td class="flex flex-wrap gap-2 px-4 py-2">
                <button type="button" class="text-xs text-blue-600 hover:underline" @click="updateUser(user, { is_active: !user.is_active })">
                  {{ user.is_active ? 'Disable' : 'Enable' }}
                </button>
                <button type="button" class="text-xs text-orange-600 hover:underline" @click="resetPassword(user)">
                  Reset password
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- Audit -->
    <section v-if="activeTab === 'audit'" class="space-y-4">
      <div class="flex items-center gap-3">
        <button type="button" class="rounded border px-3 py-1.5 text-sm" @click="loadAudit">Refresh</button>
        <button type="button" class="rounded border px-3 py-1.5 text-sm" @click="verifyAudit">Verify hash chain</button>
        <span v-if="auditValid !== null" class="text-sm" :class="auditValid ? 'text-green-700' : 'text-red-700'">
          {{ auditValid ? 'Audit chain valid' : 'Audit chain INVALID' }}
        </span>
      </div>
      <div class="overflow-x-auto rounded-lg border bg-white">
        <table class="w-full text-sm">
          <thead class="bg-gray-50">
            <tr>
              <th class="px-4 py-2 text-left font-medium text-gray-600">Time</th>
              <th class="px-4 py-2 text-left font-medium text-gray-600">Actor</th>
              <th class="px-4 py-2 text-left font-medium text-gray-600">Action</th>
              <th class="px-4 py-2 text-left font-medium text-gray-600">Target</th>
            </tr>
          </thead>
          <tbody class="divide-y">
            <tr v-for="event in auditEvents" :key="event.id">
              <td class="px-4 py-2 text-gray-500">{{ formatTime(event.occurred_at) }}</td>
              <td class="px-4 py-2">{{ event.actor }}</td>
              <td class="px-4 py-2">{{ event.action }}</td>
              <td class="px-4 py-2">{{ event.target }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- Alert rules -->
    <section v-if="activeTab === 'alerts'" class="space-y-4">
      <div class="rounded-lg border bg-white p-4">
        <h3 class="mb-3 font-medium">Add / Update Alert Rule</h3>
        <div class="grid gap-3 sm:grid-cols-6">
          <input v-model="ruleForm.sop_id" placeholder="SOP ID (* for any)" class="rounded border px-3 py-2 text-sm" />
          <input v-model="ruleForm.step_id" placeholder="Step ID (* for any)" class="rounded border px-3 py-2 text-sm" />
          <select v-model="ruleForm.level" class="rounded border px-2 py-2 text-sm">
            <option value="info">info</option>
            <option value="warning">warning</option>
            <option value="critical">critical</option>
          </select>
          <input v-model.number="ruleForm.escalation_count" type="number" min="1" class="rounded border px-3 py-2 text-sm" />
          <input v-model.number="ruleForm.cooldown" type="number" min="0" class="rounded border px-3 py-2 text-sm" />
          <button type="button" class="rounded bg-blue-600 px-3 py-2 text-sm text-white" @click="saveRule">Save</button>
        </div>
      </div>
      <div class="divide-y rounded-lg border bg-white">
        <div v-for="rule in rules" :key="`${rule.sop_id}/${rule.step_id}`" class="flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
          <span>{{ rule.sop_id }} / {{ rule.step_id }} · {{ rule.level }} · escalation {{ rule.escalation_count }} · cooldown {{ rule.cooldown }}s</span>
          <button type="button" class="text-xs text-red-600 hover:underline" @click="deleteRule(rule)">Delete</button>
        </div>
        <div v-if="rules.length === 0" class="p-6 text-center text-gray-400">No alert rules configured.</div>
      </div>
    </section>

    <!-- Bindings -->
    <section v-if="activeTab === 'bindings'" class="space-y-4">
      <div class="rounded-lg border bg-white p-4">
        <h3 class="mb-3 font-medium">Bind Camera to SOP</h3>
        <div class="grid gap-3 sm:grid-cols-4">
          <input v-model="bindingForm.camera_id" placeholder="Camera ID (default)" class="rounded border px-3 py-2 text-sm" />
          <input v-model="bindingForm.sop_id" placeholder="SOP ID" class="rounded border px-3 py-2 text-sm" />
          <button type="button" class="rounded bg-blue-600 px-3 py-2 text-sm text-white" @click="saveBinding">Bind</button>
        </div>
      </div>
      <div class="divide-y rounded-lg border bg-white">
        <div v-for="binding in bindings" :key="`${binding.camera_id}/${binding.sop_id}`" class="flex items-center justify-between p-3 text-sm">
          <span>{{ binding.camera_id || 'default' }} → {{ binding.sop_id }}</span>
          <button type="button" class="text-xs text-red-600 hover:underline" @click="deleteBinding(binding)">Remove</button>
        </div>
        <div v-if="bindings.length === 0" class="p-6 text-center text-gray-400">No bindings.</div>
      </div>
    </section>

    <!-- Integrations -->
    <section v-if="activeTab === 'integrations'" class="space-y-4">
      <div class="rounded-lg border bg-white">
        <div class="border-b p-4 font-medium">Integration ACKs</div>
        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead class="bg-gray-50">
              <tr>
                <th class="px-4 py-2 text-left font-medium text-gray-600">Event</th>
                <th class="px-4 py-2 text-left font-medium text-gray-600">Sink</th>
                <th class="px-4 py-2 text-left font-medium text-gray-600">Status</th>
                <th class="px-4 py-2 text-left font-medium text-gray-600">Updated</th>
              </tr>
            </thead>
            <tbody class="divide-y">
              <tr v-for="ack in acks" :key="ack.id">
                <td class="px-4 py-2 font-mono text-xs">{{ ack.event_id }}</td>
                <td class="px-4 py-2">{{ ack.sink }}</td>
                <td class="px-4 py-2">{{ ack.status }}</td>
                <td class="px-4 py-2 text-gray-500">{{ formatTime(ack.acked_at || ack.created_at) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <div class="rounded-lg border bg-white">
        <div class="border-b p-4 font-medium">Dead Letters</div>
        <div class="divide-y">
          <div v-for="letter in deadLetters" :key="letter.id" class="flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
            <div class="min-w-0">
              <div class="font-mono text-xs">{{ letter.id }} · {{ letter.sink_name }} · {{ letter.event_type }}</div>
              <div class="truncate text-xs text-gray-500">{{ letter.error || '' }}</div>
            </div>
            <div class="flex gap-3">
              <button type="button" class="text-xs text-blue-600 hover:underline" @click="replayDeadLetter(letter)">Replay</button>
              <button type="button" class="text-xs text-red-600 hover:underline" @click="deleteDeadLetter(letter)">Delete</button>
            </div>
          </div>
          <div v-if="deadLetters.length === 0" class="p-6 text-center text-gray-400">No dead letters.</div>
        </div>
      </div>
    </section>

    <!-- Maintenance -->
    <section v-if="activeTab === 'maintenance'" class="space-y-4">
      <div class="rounded-lg border bg-white p-4">
        <div class="mb-3 flex items-center justify-between">
          <h3 class="font-medium">Storage &amp; Retention</h3>
          <div class="flex gap-2">
            <button type="button" class="rounded border px-3 py-1.5 text-sm" @click="loadMaintenance">Refresh</button>
            <button type="button" class="rounded bg-orange-600 px-3 py-1.5 text-sm text-white" @click="runCleanup">
              Run cleanup now
            </button>
          </div>
        </div>
        <div v-if="maintenance" class="space-y-2 text-sm">
          <div>Retention enabled: <strong>{{ maintenance.retention.enabled }}</strong> · records {{ maintenance.retention.record_retention_days }}d · screenshots {{ maintenance.retention.screenshot_retention_days }}d</div>
          <div v-for="path in maintenance.storage.paths" :key="path.path" class="rounded border p-2 text-xs">
            {{ path.path }} — {{ path.percent_free }}% free ({{ formatBytes(path.free_bytes) }} / {{ formatBytes(path.total_bytes) }})
          </div>
          <div v-for="warning in maintenance.storage.warnings" :key="warning" class="text-red-600">{{ warning }}</div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import http from '../api/http'
import { useI18n } from '../i18n'

const tabs = [
  { id: 'users', labelKey: 'admin.users' },
  { id: 'audit', labelKey: 'admin.audit' },
  { id: 'alerts', labelKey: 'admin.alertRules' },
  { id: 'bindings', labelKey: 'admin.bindings' },
  { id: 'integrations', labelKey: 'admin.integrations' },
  { id: 'maintenance', labelKey: 'admin.maintenance' },
]
const { t } = useI18n()
const activeTab = ref('users')
const error = ref('')
const notice = ref('')

const users = ref([])
const auditEvents = ref([])
const auditValid = ref(null)
const rules = ref([])
const bindings = ref([])
const acks = ref([])
const deadLetters = ref([])
const maintenance = ref(null)

const userForm = reactive({ username: '', password: '', role: 'operator' })
const ruleForm = reactive({
  sop_id: '',
  step_id: '',
  level: 'warning',
  escalation_count: 3,
  cooldown: 0,
})
const bindingForm = reactive({ camera_id: 'default', sop_id: '' })

function clearMessages() {
  error.value = ''
  notice.value = ''
}

function reportError(err) {
  error.value = err.response?.data?.detail || err.message || 'Request failed'
}

async function switchTab(tabId) {
  activeTab.value = tabId
  clearMessages()
  await loadActive()
}

async function loadActive() {
  try {
    if (activeTab.value === 'users') await loadUsers()
    else if (activeTab.value === 'audit') await loadAudit()
    else if (activeTab.value === 'alerts') await loadRules()
    else if (activeTab.value === 'bindings') await loadBindings()
    else if (activeTab.value === 'integrations') await loadIntegrations()
    else if (activeTab.value === 'maintenance') await loadMaintenance()
  } catch (err) {
    reportError(err)
  }
}

async function loadUsers() {
  const { data } = await http.get('/api/auth/users')
  users.value = data.users || []
}

async function createUser() {
  clearMessages()
  try {
    await http.post('/api/auth/users', { ...userForm })
    Object.assign(userForm, { username: '', password: '', role: 'operator' })
    notice.value = 'User created'
    await loadUsers()
  } catch (err) {
    reportError(err)
  }
}

async function updateUser(user, payload) {
  clearMessages()
  try {
    await http.patch(`/api/auth/users/${user.id}`, payload)
    notice.value = 'User updated'
    await loadUsers()
  } catch (err) {
    reportError(err)
  }
}

async function resetPassword(user) {
  const password = window.prompt(`New password for ${user.username} (12+ characters):`)
  if (!password) return
  await updateUser(user, { password })
}

async function loadAudit() {
  const { data } = await http.get('/api/audit/', { params: { limit: 200 } })
  auditEvents.value = data.events || []
}

async function verifyAudit() {
  clearMessages()
  try {
    const { data } = await http.get('/api/audit/verify')
    auditValid.value = !!data.valid
  } catch (err) {
    reportError(err)
  }
}

async function loadRules() {
  const { data } = await http.get('/api/alerts/rules')
  rules.value = data.rules || []
}

async function saveRule() {
  clearMessages()
  try {
    await http.post('/api/alerts/rules', { ...ruleForm })
    notice.value = 'Alert rule saved'
    await loadRules()
  } catch (err) {
    reportError(err)
  }
}

async function deleteRule(rule) {
  clearMessages()
  try {
    await http.delete(`/api/alerts/rules/${encodeURIComponent(rule.sop_id)}/${encodeURIComponent(rule.step_id)}`)
    notice.value = 'Alert rule deleted'
    await loadRules()
  } catch (err) {
    reportError(err)
  }
}

async function loadBindings() {
  const { data } = await http.get('/api/bindings/')
  bindings.value = data.bindings || []
}

async function saveBinding() {
  clearMessages()
  try {
    await http.post('/api/bindings/', {
      camera_id: bindingForm.camera_id || 'default',
      sop_id: bindingForm.sop_id,
    })
    notice.value = 'Binding saved'
    bindingForm.sop_id = ''
    await loadBindings()
  } catch (err) {
    reportError(err)
  }
}

async function deleteBinding(binding) {
  clearMessages()
  try {
    await http.delete(`/api/bindings/${encodeURIComponent(binding.camera_id)}/${encodeURIComponent(binding.sop_id)}`)
    notice.value = 'Binding removed'
    await loadBindings()
  } catch (err) {
    reportError(err)
  }
}

async function loadIntegrations() {
  const [ackRes, deadRes] = await Promise.all([
    http.get('/api/integrations/acks', { params: { limit: 100 } }),
    http.get('/api/integrations/dead-letters', { params: { limit: 100 } }),
  ])
  acks.value = ackRes.data.acks || []
  deadLetters.value = deadRes.data.dead_letters || []
}

async function replayDeadLetter(letter) {
  clearMessages()
  try {
    await http.post(`/api/integrations/dead-letters/${encodeURIComponent(letter.id)}/replay`)
    notice.value = 'Dead letter re-queued'
    await loadIntegrations()
  } catch (err) {
    reportError(err)
  }
}

async function deleteDeadLetter(letter) {
  clearMessages()
  try {
    await http.delete(`/api/integrations/dead-letters/${encodeURIComponent(letter.id)}`)
    notice.value = 'Dead letter deleted'
    await loadIntegrations()
  } catch (err) {
    reportError(err)
  }
}

async function loadMaintenance() {
  const { data } = await http.get('/api/maintenance/status')
  maintenance.value = data
}

async function runCleanup() {
  clearMessages()
  try {
    const { data } = await http.post('/api/maintenance/cleanup')
    notice.value = `Cleanup removed ${data.deleted_records} records and ${data.deleted_screenshots} screenshots`
    await loadMaintenance()
  } catch (err) {
    reportError(err)
  }
}

function formatTime(ts) {
  if (!ts) return '-'
  return new Date(ts).toLocaleString()
}

function formatBytes(value) {
  if (!Number.isFinite(value)) return '-'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let size = value
  let index = 0
  while (size >= 1024 && index < units.length - 1) {
    size /= 1024
    index += 1
  }
  return `${size.toFixed(1)} ${units[index]}`
}

onMounted(loadActive)
</script>
