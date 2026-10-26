<template>
    <section class="alarms-panel">
        <div class="alarms-content">
            <section
                v-if="!isLoading && !error"
                class="alarm-summary-section"
                aria-labelledby="alarm-summary-title"
            >
                <div class="alarm-summary-header">
                    <h1 id="alarm-summary-title">类型汇总</h1>
                    <span>按报警类型统计</span>
                </div>
                <div v-if="alarmTypeSummary.length" class="alarm-summary-grid">
                    <article
                        v-for="summary in alarmTypeSummary"
                        :key="summary.alarm_type || 'unclassified'"
                        class="alarm-summary-card"
                    >
                        <span>{{ summary.alarm_type || '—' }}</span>
                        <strong>{{ summary.count }}</strong>
                        <small>条消息</small>
                    </article>
                </div>
                <p v-else class="alarm-summary-empty">暂无分类数据</p>
            </section>

            <header class="alarms-header">
                <div>
                    <h1>消息列表</h1>
                </div>
                <label class="alarm-filter">
                    <span>报警类型</span>
                    <select v-model="selectedAlarmType" @change="changeFilter">
                        <option value="">全部报警类型</option>
                        <option v-for="alarmType in alarmTypes" :key="alarmType" :value="alarmType">
                            {{ alarmType }}
                        </option>
                    </select>
                </label>
            </header>

            <p v-if="isLoading" class="alarm-state">正在加载报警消息…</p>
            <p v-else-if="error" class="alarm-state alarm-error" role="alert">{{ error }}</p>

            <section v-else-if="messages.length" class="alarm-list-section" aria-labelledby="alarm-list-title">
                <div class="alarm-list-header">
                    <h2 id="alarm-list-title">消息记录</h2>
                    <span>共 {{ total }} 条消息</span>
                </div>
                <div class="alarm-table-wrap">
                    <table class="alarm-table">
                        <thead>
                            <tr>
                                <!-- <th scope="col">接收时间</th> -->
                                <th scope="col">设备 SN</th>
                                <th scope="col">报警类型</th>
                                <th scope="col">设备</th>

                                <!-- <th scope="col">消息类型</th> -->
                                <th scope="col">报警时间</th>
                                <th scope="col">状态</th>
                                <th scope="col">原始消息</th>
                            </tr>
                        </thead>
                        <tbody>
                            <template v-for="message in messages" :key="message.id">
                                <tr>
                                    <td class="alarm-sn-cell">{{ message.device_sn || '—' }}</td>
                                    <!-- <td class="alarm-time-cell">
                                        <time :datetime="message.received_at">{{ formatTime(message.received_at) }}</time>
                                    </td> -->
                                    <td>
                                        <span class="alarm-type">{{ alarmTypeLabel(message) }}</span>
                                    </td>
                                    <td>{{ message.device_name || message.device_sn || '未知设备' }}</td>

                                    <!-- <td>{{ message.message_type }}</td> -->
                                    <td class="alarm-time-cell">{{ formatTime(message.alarm_time) }}</td>
                                    <td>
                                        <span class="alarm-status">{{ message.alarm_status || '—' }}</span>
                                    </td>
                                    <td>
                                        <button
                                            v-if="Object.keys(message.message_data).length"
                                            type="button"
                                            class="alarm-detail-toggle"
                                            :aria-expanded="expandedMessageId === message.id"
                                            @click="toggleMessageDetails(message.id)"
                                        >
                                            {{ expandedMessageId === message.id ? '收起' : '查看' }}
                                        </button>
                                        <span v-else>—</span>
                                    </td>
                                </tr>
                                <tr v-if="expandedMessageId === message.id" class="alarm-detail-row">
                                    <td colspan="6">
                                        <pre>{{ formatMessageData(message.message_data) }}</pre>
                                    </td>
                                </tr>
                            </template>
                        </tbody>
                    </table>
                </div>
                <nav v-if="totalPages > 1" class="alarm-pagination" aria-label="报警消息分页">
                    <button
                        type="button"
                        :disabled="currentPage <= 1 || isLoading"
                        @click="goToPage(currentPage - 1)"
                    >
                        上一页
                    </button>
                    <span>第 {{ currentPage }} / {{ totalPages }} 页</span>
                    <button
                        type="button"
                        :disabled="currentPage >= totalPages || isLoading"
                        @click="goToPage(currentPage + 1)"
                    >
                        下一页
                    </button>
                </nav>
            </section>

            <section v-else class="alarm-empty">
                <p>{{ selectedAlarmType ? '当前报警类型暂无消息。' : '还没有收到报警消息。' }}</p>
            </section>
        </div>
    </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { fetchAlarmMessages } from '../composables/useAlarmMessages'
import type { AlarmMessage, AlarmTypeSummary } from '../types'

interface Props {
    apiBaseUrl: string
}

const props = defineProps<Props>()

const messages = ref<AlarmMessage[]>([])
const alarmTypes = ref<string[]>([])
const alarmTypeSummary = ref<AlarmTypeSummary[]>([])
const selectedAlarmType = ref('')
const currentPage = ref(1)
const pageSize = 10
const total = ref(0)
const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))
const isLoading = ref(false)
const error = ref('')
const expandedMessageId = ref<string | null>(null)

onMounted(loadMessages)

async function loadMessages() {
    isLoading.value = true
    error.value = ''
    try {
        const response = await fetchAlarmMessages(
            props.apiBaseUrl,
            selectedAlarmType.value,
            currentPage.value,
            pageSize,
        )
        messages.value = response.messages
        alarmTypes.value = response.alarm_types
        alarmTypeSummary.value = response.alarm_type_summary
        total.value = response.total
    } catch (requestError) {
        error.value = requestError instanceof Error ? requestError.message : '加载报警消息失败'
    } finally {
        isLoading.value = false
    }
}

function changeFilter() {
    currentPage.value = 1
    void loadMessages()
}

function goToPage(page: number) {
    if (page < 1 || page > totalPages.value || page === currentPage.value) {
        return
    }
    currentPage.value = page
    void loadMessages()
}

function toggleMessageDetails(messageId: string) {
    expandedMessageId.value = expandedMessageId.value === messageId ? null : messageId
}

function alarmTypeLabel(message: AlarmMessage) {
    if (message.message_type === 'device_login_message') {
        return 'online'
    }
    if (message.message_type === 'device_logout_message') {
        return 'offline'
    }
    return message.alarm_type || '—'
}

function formatTime(value: string) {
    const date = new Date(value)
    return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN')
}

function formatMessageData(value: Record<string, unknown>) {
    return JSON.stringify(value, null, 2)
}
</script>
