<template>
    <div class="offline-alert-overlay">
        <section
            class="offline-alert-dialog"
            role="alertdialog"
            aria-labelledby="offline-alert-title"
            aria-describedby="offline-alert-description"
        >
            <div class="offline-alert-heading">
                <span class="offline-alert-icon" aria-hidden="true">!</span>
                <div>
                    <h2 id="offline-alert-title">{{ alertTitle }}</h2>
                    <p id="offline-alert-description">{{ alertDescription }}</p>
                </div>
            </div>

            <dl class="offline-alert-details">
                <div>
                    <dt>设备</dt>
                    <dd>{{ alert.device_name || alert.device_sn || '未知设备' }}</dd>
                </div>
                <div>
                    <dt>设备 SN</dt>
                    <dd>{{ alert.device_sn || '—' }}</dd>
                </div>
                <div>
                    <dt>{{ timeLabel }}</dt>
                    <dd>{{ formatTime(alert.alarm_time) }}</dd>
                </div>
            </dl>

            <footer class="offline-alert-actions">
                <button type="button" class="offline-alert-close" @click="emit('close')">
                    关闭
                </button>
                <button type="button" class="offline-alert-view" @click="emit('view')">
                    查看消息
                </button>
            </footer>
        </section>
    </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import type { AlarmMessage } from '../types'

const props = defineProps<{ alert: AlarmMessage }>()

const isOnline = computed(() => props.alert.message_type === 'device_login_message')
const alertTitle = computed(() => (isOnline.value ? '设备上线' : '设备离线'))
const alertDescription = computed(() =>
    isOnline.value ? '收到设备上线消息。' : '收到设备离线消息，请及时处理。',
)
const timeLabel = computed(() => (isOnline.value ? '上线时间' : '离线时间'))

const emit = defineEmits<{
    close: []
    view: []
}>()

function formatTime(value: string) {
    const date = new Date(value)
    return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN')
}
</script>
