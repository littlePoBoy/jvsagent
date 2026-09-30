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
                            <button type="button" @click="toggleTask(task)">
                                {{ task.status === 'active' ? '暂停' : '恢复' }}
                            </button>
                            <button type="button" class="task-delete" @click="deleteTask(task.id)">
                                删除
                            </button>
                        </div>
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
import { computed, nextTick, ref, watch } from 'vue'

import AgentComposer from './AgentComposer.vue'
import type { DeviceListResponse, ScheduledTask, TaskFilter } from '../types'

interface Props {
    deviceList: DeviceListResponse | null
    isLoadingDevices: boolean
    deviceError: string
}

const props = defineProps<Props>()

const STORAGE_KEY = 'jvs-agent-scheduled-tasks'

const draft = ref('')
const feedback = ref('')
const filter = ref<TaskFilter>('active')
const isRecommendationsExpanded = ref(true)
const taskComposer = ref<InstanceType<typeof AgentComposer> | null>(null)
const tasks = ref<ScheduledTask[]>(readTasks())

const recommendations = [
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

watch(
    tasks,
    (value) => {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(value))
    },
    { deep: true },
)

function readTasks(): ScheduledTask[] {
    try {
        const raw = localStorage.getItem(STORAGE_KEY)
        const parsed: unknown = raw ? JSON.parse(raw) : []
        return Array.isArray(parsed) ? parsed as ScheduledTask[] : []
    } catch {
        return []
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

function inferTime(prompt: string) {
    const match = prompt.match(/(\d{1,2})(?:[:：](\d{2}))?\s*(?:点|时)/)
    if (!match) {
        return ''
    }

    const hour = Number(match[1])
    const minute = Number(match[2] ?? 0)
    if (hour > 23 || minute > 59) {
        return ''
    }
    return `${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`
}

function inferSchedule(prompt: string) {
    const time = inferTime(prompt)
    if (/每小时|hourly/i.test(prompt)) {
        return '每小时'
    }
    if (/每天|每日|daily/i.test(prompt)) {
        return time ? `每天 ${time}` : '每天'
    }
    if (/工作日|weekday/i.test(prompt)) {
        return time ? `工作日 ${time}` : '工作日'
    }
    if (/每周|weekly/i.test(prompt)) {
        const weekday = prompt.match(/(?:周|星期)([一二三四五六日天])/)?.[1]
        return `${weekday ? `每周${weekday}` : '每周一'}${time ? ` ${time}` : ''}`
    }
    if (/每月|monthly/i.test(prompt)) {
        return time ? `每月 1 日 ${time}` : '每月 1 日'
    }
    if (/明天|tomorrow/i.test(prompt)) {
        return time ? `明天 ${time}` : '明天'
    }
    return '待设置'
}

function createTask() {
    const prompt = draft.value.trim()
    if (!prompt) {
        return
    }

    const title = prompt.split(/[。！？!?\n]/)[0].slice(0, 28) || '新定时任务'
    tasks.value.unshift({
        id: crypto.randomUUID(),
        title,
        instructions: prompt,
        schedule: inferSchedule(prompt),
        status: 'active',
        createdAt: new Date().toISOString(),
    })
    draft.value = ''
    feedback.value = '定时任务已创建'
    filter.value = 'active'
}

function toggleTask(task: ScheduledTask) {
    task.status = task.status === 'active' ? 'paused' : 'active'
    feedback.value = task.status === 'active' ? '任务已恢复' : '任务已暂停'
}

function deleteTask(taskId: string) {
    tasks.value = tasks.value.filter((task) => task.id !== taskId)
    feedback.value = '任务已删除'
}
</script>
