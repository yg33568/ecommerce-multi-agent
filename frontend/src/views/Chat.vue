<template>
  <div class="chat-container">
    <!-- Sidebar -->
    <aside class="sidebar">
      <div class="sidebar-header"><h2>智汇电商</h2></div>
      <div class="user-info">
        <div class="avatar">{{ (username||'?')[0].toUpperCase() }}</div>
        <div>
          <div class="uname">{{ username }}</div>
          <div class="urole">{{ roleLabel }}</div>
        </div>
      </div>
      <div class="sidebar-actions">
        <button @click="handleNewChat">+ 新对话</button>
        <button class="upload-btn" @click="$refs.fileInput.click()">上传文件</button>
        <input ref="fileInput" type="file" accept=".pdf,.xlsx,.xls,.csv" hidden @change="handleFileUpload" />
      </div>
      <div class="sidebar-footer">
        <button @click="handleLogout">退出登录</button>
      </div>
    </aside>

    <!-- Main -->
    <main class="main">
      <header class="chat-header">
        <span class="dot green"></span> 系统在线 · {{ agentsReady }}/6 Agent
      </header>

      <div class="messages" ref="msgContainer">
        <div v-if="messages.length === 0" class="welcome">
          <h1>智汇电商 AI 助手</h1>
          <p>我可以帮您:</p>
          <div class="quick-actions">
            <button v-for="q in quickQuestions" :key="q" @click="send(q)">{{ q }}</button>
          </div>
        </div>

        <div v-for="(msg, i) in messages" :key="i" :class="['message', msg.role]">
          <div class="msg-avatar">{{ msg.role === 'user' ? 'U' : 'AI' }}</div>
          <div class="msg-body">
            <div class="msg-text">{{ msg.content }}</div>
            <div v-if="msg.table" class="msg-table-wrap">
              <DataTable :columns="msg.table.columns" :rows="msg.table.rows" />
            </div>
            <div v-if="msg.chart" class="msg-chart-wrap">
              <EChartView :option="msg.chart.option" :height="320" />
            </div>
            <div v-if="msg.sources && msg.sources.length" class="msg-sources">
              <strong>Sources:</strong>
              <span v-for="s in msg.sources" :key="s.title" class="source-tag">{{ s.title }}</span>
            </div>
          </div>
        </div>

        <div v-if="loading" class="message assistant">
          <div class="msg-avatar">AI</div>
          <div class="msg-body"><span class="typing">Thinking...</span></div>
        </div>
      </div>

      <div class="input-area">
        <input v-model="input" @keydown.enter="send(input)" placeholder="Ask anything... (Enter to send)" :disabled="loading" />
        <button @click="send(input)" :disabled="loading || !input.trim()">Send</button>
      </div>
    </main>
  </div>
</template>

<script setup>
import { ref, onMounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { chat, uploadFile } from '../api'
import DataTable from '../components/DataTable.vue'
import EChartView from '../components/EChartView.vue'

const router = useRouter()
const username = ref(localStorage.getItem('username') || '')
const role = ref(localStorage.getItem('role') || 'VISITOR')
const input = ref('')
const loading = ref(false)
const messages = ref([])
const msgContainer = ref(null)
const agentsReady = ref(6)

const roleLabels = { ADMIN: 'Director', MANAGER: 'Manager', ANALYST: 'Analyst', VISITOR: 'Visitor' }
const roleLabel = roleLabels[role.value] || role.value

const quickQuestions = [
  'Count products per category',
  'Phone return policy?',
  'Forecast next 30 days sales',
  'Sales by region with chart',
]

async function send(text) {
  const msg = (text && text.trim) ? text.trim() : input.value.trim()
  if (!msg || loading.value) return
  messages.value.push({ role: 'user', content: msg })
  input.value = ''
  loading.value = true
  scrollDown()
  try {
    const res = await chat(msg)
    const d = res.data.data || {}
    messages.value.push({
      role: 'assistant', content: d.answer || 'Done',
      table: d.table || null, chart: d.chart || null, sources: d.sources || null,
    })
  } catch (e) {
    messages.value.push({ role: 'assistant', content: 'Error: ' + (e.response?.data?.message || e.message) })
  } finally {
    loading.value = false
    scrollDown()
  }
}

async function handleFileUpload(e) {
  const file = e.target.files[0]
  if (!file) return
  messages.value.push({ role: 'user', content: 'Upload: ' + file.name })
  loading.value = true
  try {
    const res = await uploadFile(file, false)
    const d = res.data.data || {}
    messages.value.push({ role: 'assistant', content: 'File parsed: ' + d.type + ' | ' + d.file_size_kb + 'KB | ' + JSON.stringify(d.statistics || {}) + (d.summary ? '\n\nSummary: ' + d.summary : '') })
  } catch (e) {
    messages.value.push({ role: 'assistant', content: 'Upload failed: ' + e.message })
  } finally {
    loading.value = false; scrollDown(); e.target.value = ''
  }
}

function handleNewChat() { messages.value = [] }
function handleLogout() { localStorage.clear(); router.push('/login') }
function scrollDown() { nextTick(() => { const el = msgContainer.value; if (el) el.scrollTop = el.scrollHeight }) }

onMounted(() => {
  messages.value.push({ role: 'assistant', content: 'Hello ' + username.value + ' (' + roleLabel + ')! I am your AI assistant with 6 specialized agents.' })
})
</script>

<style scoped>
.chat-container { display: flex; height: 100vh; background: #f7f8fa; }
.sidebar { width: 260px; background: #fff; color: #333; display: flex; flex-direction: column; flex-shrink: 0; border-right: 1px solid #eef0f2; }
.sidebar-header { padding: 20px; border-bottom: 1px solid #f0f1f3; }
.sidebar-header h2 { font-size: 16px; margin: 0; color: #2d3436; }
.user-info { display: flex; align-items: center; gap: 12px; padding: 16px 20px; border-bottom: 1px solid #f0f1f3; }
.avatar { width: 36px; height: 36px; border-radius: 50%; background: #eef2f7; display: flex; align-items: center; justify-content: center; font-weight: 600; color: #5a6268; }
.uname { font-size: 14px; font-weight: 500; color: #2d3436; }
.urole { font-size: 11px; color: #a0a5ac; }
.sidebar-actions { padding: 16px 20px; display: flex; flex-direction: column; gap: 8px; }
.sidebar-actions button { width: 100%; padding: 10px; border: 1px solid #dde1e6; border-radius: 8px; cursor: pointer; font-size: 13px; color: #5a6268; background: #fff; transition: all .2s; }
.sidebar-actions button:first-child:hover { background: #f0f5ff; border-color: #4a9eff; color: #4a9eff; }
.upload-btn { background: #f0f5ff; border-color: #d6e4ff; color: #4a9eff; }
.upload-btn:hover { background: #e6f0ff; border-color: #4a9eff; }
.sidebar-footer { margin-top: auto; padding: 16px 20px; border-top: 1px solid #f0f1f3; }
.sidebar-footer button { width: 100%; padding: 8px; background: transparent; color: #a0a5ac; border: 1px solid #e8eaed; border-radius: 6px; cursor: pointer; font-size: 12px; transition: all .2s; }
.sidebar-footer button:hover { background: #f8f9fa; color: #5a6268; border-color: #dde1e6; }
.main { flex: 1; display: flex; flex-direction: column; max-width: calc(100vw - 260px); }
.chat-header { padding: 14px 24px; background: #fff; border-bottom: 1px solid #f0f1f3; font-size: 13px; color: #6b7280; display: flex; align-items: center; gap: 8px; }
.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.dot.green { background: #34c759; }
.messages { flex: 1; overflow-y: auto; padding: 24px; }
.welcome { text-align: center; margin-top: 80px; }
.welcome h1 { font-size: 26px; color: #2d3436; margin-bottom: 8px; }
.welcome p { color: #909399; margin-bottom: 20px; }
.quick-actions { display: flex; flex-wrap: wrap; gap: 10px; justify-content: center; }
.quick-actions button { padding: 10px 20px; background: #fff; border: 1px solid #dde1e6; border-radius: 20px; cursor: pointer; font-size: 13px; color: #6b7280; transition: all .2s; }
.quick-actions button:hover { border-color: #4a9eff; color: #4a9eff; background: #f8fbff; }
.message { display: flex; gap: 12px; margin-bottom: 20px; }
.message.user { flex-direction: row-reverse; }
.message.user .msg-text { background: #4a9eff; color: #fff; }
.message.assistant .msg-text { background: #fff; border: 1px solid #e8eaed; }
.msg-avatar { width: 32px; height: 32px; display: flex; align-items: center; justify-content: center; font-size: 13px; flex-shrink: 0; font-weight: 600; color: #6b7280; background: #f0f2f5; border-radius: 8px; }
.msg-body { max-width: 75%; }
.msg-text { padding: 12px 16px; border-radius: 12px; font-size: 14px; line-height: 1.6; white-space: pre-wrap; word-break: break-word; }
.message.user .msg-text { border-bottom-right-radius: 4px; }
.message.assistant .msg-text { border-bottom-left-radius: 4px; }
.msg-table-wrap { margin-top: 10px; background: #fff; border-radius: 8px; overflow: hidden; border: 1px solid #e8eaed; }
.msg-chart-wrap { margin-top: 10px; background: #fff; border-radius: 8px; padding: 12px; border: 1px solid #e8eaed; }
.msg-sources { margin-top: 8px; font-size: 12px; color: #909399; display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.source-tag { background: #f0f5ff; color: #4a9eff; padding: 2px 10px; border-radius: 10px; font-size: 11px; }
.typing { color: #909399; font-style: italic; }
.input-area { display: flex; gap: 10px; padding: 16px 24px; background: #fff; border-top: 1px solid #f0f1f3; }
.input-area input { flex: 1; padding: 12px 18px; border: 1px solid #dde1e6; border-radius: 24px; font-size: 14px; outline: none; background: #fafbfc; transition: all .2s; }
.input-area input:focus { border-color: #4a9eff; box-shadow: 0 0 0 3px rgba(74,158,255,0.1); background: #fff; }
.input-area button { width: 60px; border-radius: 24px; background: #4a9eff; color: #fff; border: none; cursor: pointer; font-size: 14px; transition: background .2s; }
.input-area button:hover:not(:disabled) { background: #3c86e6; }
.input-area button:disabled { opacity: 0.5; }
</style>
