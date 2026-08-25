<script setup lang="ts">
import { nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'

import { readConversationId, streamChat } from './composables/useChatStream'
import type { ChatMessage, ToolCall } from './types'
import { renderMarkdown } from './utils/renderMarkdown'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

const input = ref('')
const messages = ref<ChatMessage[]>([])
const conversationId = ref<string | null>(null)
const isStreaming = ref(false)
const error = ref('')
const conversationEl = ref<HTMLElement | null>(null)
let activeRequest: AbortController | null = null
let scrollScheduled = false

function scrollToLatest() {
  if (scrollScheduled) {
    return
  }
  scrollScheduled = true
  nextTick(() => {
    conversationEl.value?.scrollTo({ top: conversationEl.value.scrollHeight })
    scrollScheduled = false
  })
}

watch(() => messages.value.length, scrollToLatest)

onBeforeUnmount(() => activeRequest?.abort())

function toolLabel(name: string) {
  return name.replaceAll('_', ' ')
}

function statusLabel(status: ToolCall['status']) {
  return {
    running: '执行中',
    complete: '已完成',
    error: '失败',
  }[status]
}

async function sendMessage() {
  const message = input.value.trim()
  if (!message || isStreaming.value) {
    return
  }

  error.value = ''
  input.value = ''
  messages.value.push({
    id: crypto.randomUUID(),
    role: 'user',
    content: message,
  })
  const assistantMessage = reactive<ChatMessage>({
    id: crypto.randomUUID(),
    role: 'assistant',
    content: '',
    tools: [],
    status: 'streaming',
  })
  messages.value.push(assistantMessage)
  isStreaming.value = true
  activeRequest = new AbortController()

  try {
    await streamChat({
      apiBaseUrl: API_BASE_URL,
      message,
      conversationId: conversationId.value,
      signal: activeRequest.signal,
      onEvent: ({ event, data }) => {
        const id = String(data.tool_call_id ?? '')
        const tool = assistantMessage.tools?.find((item) => item.id === id)

        if (event === 'text') {
          assistantMessage.content += String(data.content ?? '')
        } else if (event === 'reasoning') {
          assistantMessage.reasoningContent =
            (assistantMessage.reasoningContent ?? '') + String(data.reasoning_content ?? '')
        } else if (event === 'tool_start') {
          assistantMessage.tools?.push({
            id,
            name: String(data.tool_name ?? 'unknown_tool'),
            status: 'running',
          })
        } else if (event === 'tool_complete' && tool) {
          tool.status = 'complete'
          tool.detail = String(data.content ?? '')
        } else if (event === 'tool_error' && tool) {
          tool.status = 'error'
          tool.detail = String(data.error ?? '工具调用失败')
        } else if (event === 'done') {
          const nextConversationId = readConversationId(data.conversation_id)
          if (nextConversationId) {
            conversationId.value = nextConversationId
            assistantMessage.status = 'complete'
          } else {
            assistantMessage.status = 'error'
            error.value = '服务端未返回有效的会话 ID'
          }
        } else if (event === 'error') {
          assistantMessage.status = 'error'
          error.value = String(data.error ?? 'Agent 请求失败')
        }
        scrollToLatest()
      },
    })
  } catch (requestError) {
    if (requestError instanceof DOMException && requestError.name === 'AbortError') {
      assistantMessage.status = 'complete'
    } else {
      assistantMessage.status = 'error'
      error.value = requestError instanceof Error ? requestError.message : '网络连接失败'
    }
  } finally {
    activeRequest = null
    isStreaming.value = false
    scrollToLatest()
  }
}
</script>

<template>
  <main class="shell">
    <header class="topbar">
      <div class="brand">
        <span class="brand-mark">J</span>
        <div>
          <p class="eyebrow">DEVICE INTELLIGENCE</p>
          <h1>JVS Agent</h1>
        </div>
      </div>
      <p class="connection" :class="{ active: !isStreaming }">
        <span></span>{{ isStreaming ? 'Agent 处理中' : '服务已连接' }}
      </p>
    </header>

    <section ref="conversationEl" class="conversation" :aria-busy="isStreaming">
      <div v-if="messages.length === 0" class="welcome">
        <p class="eyebrow">COMMAND CENTER</p>
        <h2>需要处理哪台设备？</h2>
        <p>查询状态、调整视频参数，或让 Agent 执行巡检。</p>
        <div class="suggestions">
          <button type="button" @click="input = '查看 camera-001 的设备信息'">
            查看 camera-001 状态
          </button>
          <button type="button" @click="input = '巡检所有设备的在线状态'">
            巡检所有设备
          </button>
        </div>
      </div>

      <article v-for="message in messages" :key="message.id" class="message" :class="message.role">
        <div class="message-meta">{{ message.role === 'user' ? '操作员' : 'JVS Agent' }}</div>
        <p v-if="message.role === 'user'" class="message-content">{{ message.content }}</p>
        <template v-else>
          <details v-if="message.reasoningContent" class="reasoning" open>
            <summary>思考过程</summary>
            <div class="reasoning-content">{{ message.reasoningContent }}</div>
          </details>
          <ul v-if="message.tools?.length" class="tool-list" aria-label="工具调用状态">
            <li v-for="tool in message.tools" :key="tool.id" :class="tool.status">
              <span class="tool-status"></span>
              <span>{{ toolLabel(tool.name) }}</span>
              <small>{{ statusLabel(tool.status) }}<template v-if="tool.detail"> · {{ tool.detail }}</template></small>
            </li>
          </ul>
          <div
            v-if="message.content"
            class="message-content markdown-body"
            v-html="renderMarkdown(message.content)"
          ></div>
          <p v-else-if="message.status === 'streaming'" class="typing">正在生成回复</p>
        </template>
      </article>
    </section>

    <footer class="composer">
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <form @submit.prevent="sendMessage">
        <label class="sr-only" for="chat-input">输入给 Agent 的消息</label>
        <textarea
          id="chat-input"
          v-model="input"
          :disabled="isStreaming"
          placeholder="输入设备操作或问题…"
          rows="1"
          @keydown.enter.exact.prevent="sendMessage"
        ></textarea>
        <button type="submit" :disabled="isStreaming || !input.trim()">
          {{ isStreaming ? '处理中' : '发送' }}
        </button>
      </form>
      <p class="composer-hint">Enter 发送 · Shift + Enter 换行</p>
    </footer>
  </main>
</template>
