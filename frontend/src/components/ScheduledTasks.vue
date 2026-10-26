<template>
    <section class="tasks-panel">
        <div class="tasks-content">
            <header class="tasks-header">
                <div>
                    <h1>定时任务</h1>
                    <p>让 JVS Agent 帮你安排任务、设置提醒，或跟踪更新。</p>
                </div>
                <!-- <label class="task-filter">
                    <span class="sr-only">筛选任务</span>
                    <select v-model="filter">
                        <option value="active">活动</option>
                        <option value="paused">已暂停</option>
                        <option value="all">全部</option>
                    </select>
                </label> -->
            </header>

            <div class="composer task-composer-shell">
                <!-- <button
                    type="button"
                    class="task-composer-plus"
                    aria-label="输入任务描述"
                    @click="focusTaskInput"
                >
                    ＋
                </button> -->
                <AgentComposer
                    ref="taskComposer"
                    class="task-composer"
                    v-model="draft"
                    input-id="scheduled-task-input"
                    label="安排任务"
                    placeholder="安排任务"
                    submit-label="创建定时任务"
                    :device-list="props.deviceList"
                    :is-loading-devices="props.isLoadingDevices"
                    :device-error="props.deviceError"
                    @submit="createTask"
                />
            </div>

            <p v-if="feedback" class="task-feedback" role="status">{{ feedback }}</p>

            <section v-if="filteredTasks.length" class="task-list-section" aria-labelledby="task-list-title">
                <div class="task-list-header">
                    <h2 id="task-list-title">我的任务</h2>
                    <span>{{ filteredTasks.length }} 个任务</span>
                </div>
                <ol class="task-list">
                    <li v-for="task in filteredTasks" :key="task.id" class="task-item">
                        <div class="task-item-copy">
                            <h3>{{ task.title }}</h3>
                            <p>{{ task.instructions }}</p>
                            <div class="task-meta">
                                <span>⏱ {{ task.schedule }}</span>
                                <span :class="['task-status', task.status]">
                                    {{ task.status === 'active' ? '活动' : '已暂停' }}
                                </span>
                            </div>
                        </div>
                        <div class="task-actions">
                            <button
                                type="button"
                                class="task-history-toggle"
                                :aria-expanded="expandedTaskId === task.id"
                                @click="toggleTaskHistory(task.id)"
                            >
                                执行记录
                            </button>
                            <button type="button" @click="toggleTask(task)">
                                {{ task.status === 'active' ? '暂停' : '恢复' }}
                            </button>
                            <button type="button" class="task-delete" @click="deleteTask(task.id)">
                                删除
                            </button>
                        </div>
                        <section v-if="expandedTaskId === task.id" class="task-history">
                            <p v-if="isLoadingRuns">正在加载执行记录…</p>
                            <ol v-else class="task-run-list">
                                <li
                                    v-for="run in taskRuns"
                                    :key="run.id"
                                    :class="['task-run-item', `is-${run.status}`]"
                                >
                                    <div class="task-run-meta">
                                        <strong>
                                            {{ formatRunTime(run.finished_at || run.scheduled_for) }}
                                        </strong>
                                        <span>{{ runStatusLabel(run.status) }}</span>
                                    </div>
                                    <p>{{ run.result_summary || run.error || '没有执行结果' }}</p>
                                </li>
                                <li v-if="taskRuns.length === 0" class="task-run-empty">
                                    还没有执行记录
                                </li>
                            </ol>
                        </section>
                    </li>
                </ol>
            </section>

            <section v-else class="task-empty">
                <p>还没有定时任务。描述你想自动完成的事情，JVS Agent 会帮你安排。</p>
            </section>

            <section class="task-recommendations" aria-labelledby="task-recommendations-title">
                <button
                    type="button"
                    class="task-recommendations-toggle"
                    :aria-expanded="isRecommendationsExpanded"
                    @click="toggleRecommendations"
                >
                    <span id="task-recommendations-title">推荐</span>
                    <span
                        class="task-recommendations-toggle-icon"
                        :class="{ expanded: isRecommendationsExpanded }"
                        aria-hidden="true"
                    >
                        &gt;
                    </span>
                </button>
                <div v-show="isRecommendationsExpanded" class="recommendation-list">
                    <button
                        v-for="recommendation in recommendations"
                        :key="recommendation.title"
                        type="button"
                        class="recommendation"
                        @click="useRecommendation(recommendation)"
                    >
                        <span class="recommendation-icon" aria-hidden="true">{{ recommendation.icon }}</span>
                        <span class="recommendation-copy">
                            <strong>{{ recommendation.title }}</strong>
                            <small>{{ recommendation.description }}</small>
                        </span>
                        <span class="recommendation-add" aria-hidden="true">＋</span>
                    </button>
                </div>
            </section>
        </div>
    </section>
</template>

<script setup lang="ts">
import {
    computed,
    nextTick,
    onBeforeUnmount,
    onMounted,
    ref,
} from 'vue'

import AgentComposer from './AgentComposer.vue'
import {
    createScheduledTask,
    deleteScheduledTask,
    fetchScheduledTaskRuns,
    fetchScheduledTasks,
    previewScheduledTask,
    setScheduledTaskStatus,
} from '../composables/useScheduledTasks'
import type {
    DeviceListResponse,
    ScheduledTask,
    ScheduledTaskRun,
    TaskFilter,
} from '../types'

interface Props {
    apiBaseUrl: string
    deviceList: DeviceListResponse | null
    isLoadingDevices: boolean
    deviceError: string
}

const props = defineProps<Props>()

const draft = ref('')
const feedback = ref('')
const filter = ref<TaskFilter>('all')
const isRecommendationsExpanded = ref(true)
const taskComposer = ref<InstanceType<typeof AgentComposer> | null>(null)
const tasks = ref<ScheduledTask[]>([])
const taskRuns = ref<ScheduledTaskRun[]>([])
const expandedTaskId = ref<string | null>(null)
const isLoadingTasks = ref(false)
const isLoadingRuns = ref(false)
let refreshTimer: number | undefined

const recommendations = [
    {
        icon: '!',
        title: '每日报警消息汇总',
        description: '每天汇总报警消息，按类型统计并整理重点。',
        prompt: '每天早上 9 点汇总过去 24 小时的报警消息，按报警类型统计数量，并列出重点设备和异常。',
    },
    {
        icon: '◷',
        title: '每日设备状态简报',
        description: '每天早上汇总在线和离线设备。',
        prompt: '每天早上 9 点汇总在线和离线设备，并发送状态简报。',
    },
    {
        icon: '!',
        title: '离线设备提醒',
        description: '发现设备离线时立即提醒我。',
        prompt: '发现设备离线时立即提醒我，并列出设备名称和 SN。',
    },
    {
        icon: '✓',
        title: '每周视频设备巡检',
        description: '每周一上午巡检视频设备状态。',
        prompt: '每周一上午 10 点巡检视频设备状态，并汇总异常设备。',
    },
    {
        icon: '↻',
        title: '编码配置变更跟踪',
        description: '跟踪视频编码配置更新并汇总变化。',
        prompt: '每天检查视频编码配置变化，并汇总修改内容。',
    },
]

const filteredTasks = computed(() => {
    if (filter.value === 'all') {
        return tasks.value
    }
    return tasks.value.filter((task) => task.status === filter.value)
})

onMounted(() => {
    void loadTasks()
    refreshTimer = window.setInterval(() => void loadTasks(), 30_000)
})
onBeforeUnmount(() => {
    if (refreshTimer !== undefined) {
        window.clearInterval(refreshTimer)
    }
})

async function loadTasks() {
    isLoadingTasks.value = true
    feedback.value = ''
    try {
        tasks.value = await fetchScheduledTasks(props.apiBaseUrl)
    } catch (error) {
        feedback.value = error instanceof Error ? error.message : '加载定时任务失败'
    } finally {
        isLoadingTasks.value = false
    }
}

function formatRunTime(value: string) {
    return new Date(value).toLocaleString('zh-CN', {
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
    })
}

function runStatusLabel(status: ScheduledTaskRun['status']) {
    const labels: Record<ScheduledTaskRun['status'], string> = {
        running: '执行中',
        succeeded: '成功',
        failed: '失败',
        blocked: '已阻止',
        missed: '已错过',
    }
    return labels[status]
}

async function toggleTaskHistory(taskId: string) {
    if (expandedTaskId.value === taskId) {
        expandedTaskId.value = null
        taskRuns.value = []
        return
    }

    expandedTaskId.value = taskId
    isLoadingRuns.value = true
    try {
        taskRuns.value = await fetchScheduledTaskRuns(props.apiBaseUrl, taskId)
    } catch (error) {
        feedback.value = error instanceof Error ? error.message : '加载执行记录失败'
        taskRuns.value = []
    } finally {
        isLoadingRuns.value = false
    }
}

function toggleRecommendations() {
    isRecommendationsExpanded.value = !isRecommendationsExpanded.value
}

function useRecommendation(recommendation: (typeof recommendations)[number]) {
    draft.value = recommendation.prompt
    feedback.value = ''
    nextTick(() => {
        taskComposer.value?.focusAtEnd()
    })
}

async function createTask(submittedPrompt: string) {
    const prompt = submittedPrompt.trim()
    if (!prompt) {
        return
    }

    isLoadingTasks.value = true
    feedback.value = ''
    try {
        const parsed = await previewScheduledTask(props.apiBaseUrl, prompt)
        if (parsed.needs_clarification) {
            feedback.value = parsed.clarification_question || '请补充任务执行时间'
            return
        }
        const task = await createScheduledTask(props.apiBaseUrl, prompt, parsed)
        tasks.value.unshift(task)
        draft.value = ''
        feedback.value = '定时任务已创建'
        filter.value = 'active'
    } catch (error) {
        feedback.value = error instanceof Error ? error.message : '创建定时任务失败'
    } finally {
        isLoadingTasks.value = false
    }
}

async function toggleTask(task: ScheduledTask) {
    const status = task.status === 'active' ? 'paused' : 'active'
    try {
        const updated = await setScheduledTaskStatus(props.apiBaseUrl, task.id, status)
        tasks.value = tasks.value.map((item) => item.id === updated.id ? updated : item)
        feedback.value = updated.status === 'active' ? '任务已恢复' : '任务已暂停'
    } catch (error) {
        feedback.value = error instanceof Error ? error.message : '更新任务状态失败'
    }
}

async function deleteTask(taskId: string) {
    try {
        await deleteScheduledTask(props.apiBaseUrl, taskId)
        tasks.value = tasks.value.filter((task) => task.id !== taskId)
        feedback.value = '任务已删除'
    } catch (error) {
        feedback.value = error instanceof Error ? error.message : '删除任务失败'
    }
}
</script>
