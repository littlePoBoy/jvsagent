<template>
    <main class="shell">
        <aside class="sidebar">
            <div class="sidebar-header">
                <div class="brand">
                    <span class="brand-mark">J</span>
                    <div>
                        <p class="eyebrow">DEVICE INTELLIGENCE</p>
                        <h1>JVS Agent</h1>
                    </div>
                </div>
                <button type="button" class="new-conversation" :disabled="isStreaming" @click="startNewConversation">
                    <span aria-hidden="true">＋</span>
                    新建会话
                </button>
                <nav class="sidebar-menu" aria-label="功能导航">
                    <button
                        type="button"
                        class="sidebar-menu-item"
                        :class="{ active: activeView === 'tasks' }"
                        :aria-current="activeView === 'tasks' ? 'page' : undefined"
                        @click="showScheduledTasks"
                    >
                        <span class="sidebar-menu-icon" aria-hidden="true">
                            <svg viewBox="0 0 16 16" focusable="false">
                                <path d="M8 3.5v5l3 1.8"></path>
                            </svg>
                        </span>
                        定时任务
                    </button>
                    <button
                        type="button"
                        class="sidebar-menu-item"
                        :class="{ active: activeView === 'alarms' }"
                        :aria-current="activeView === 'alarms' ? 'page' : undefined"
                        @click="showAlarmMessages"
                    >
                        <span class="sidebar-menu-icon" aria-hidden="true">
                            <svg viewBox="0 0 16 16" focusable="false">
                                <path d="M8 3.2a3.2 3.2 0 0 0-3.2 3.2v2.2L3.5 11h9l-1.3-2.4V6.4A3.2 3.2 0 0 0 8 3.2Z"></path>
                                <path d="M6.4 12.2a1.7 1.7 0 0 0 3.2 0"></path>
                            </svg>
                        </span>
                        报警消息
                    </button>
                </nav>
            </div>

            <nav class="conversation-nav" aria-label="历史会话">
                <button
                    type="button"
                    class="sidebar-label conversation-history-toggle"
                    aria-controls="conversation-history-list"
                    :aria-expanded="isConversationHistoryExpanded"
                    @click="toggleConversationHistory"
                >
                    <span>历史会话</span>
                    <span
                        class="conversation-history-toggle-icon"
                        :class="{ expanded: isConversationHistoryExpanded }"
                        aria-hidden="true"
                    >
                        &gt;
                    </span>
                </button>
                <div
                    v-show="isConversationHistoryExpanded"
                    id="conversation-history-list"
                    class="conversation-history-list"
                >
                    <p v-if="isLoadingConversations" class="empty-conversations">
                        正在加载…
                    </p>
                    <p v-else-if="conversations.length === 0" class="empty-conversations">
                        暂无历史会话
                    </p>
                    <button
                        v-for="conversation in conversations"
                        :key="conversation.conversation_id"
                        type="button"
                        class="conversation-item"
                        :class="{active: conversation.conversation_id === conversationId,}"
                        :aria-current="conversation.conversation_id === conversationId ? 'true' : undefined"
                        :disabled="isStreaming || isLoadingHistory"
                        @click="selectConversation(conversation.conversation_id)"
                    >
                        {{ conversation.title }}
                    </button>
                </div>
            </nav>
            <footer class="sidebar-footer">
                <p class="connection" :class="{ active: !isStreaming }">
                    <span></span>
                    {{ isStreaming ? "Agent 处理中" : "服务已连接" }}
                    <small
                        v-if="shortCommitId"
                        class="commit-id"
                        :title="commitId"
                    >#{{ shortCommitId }}</small>
                </p>
                <button type="button" class="logout-button" @click="handleLogout">
                    退出登录
                </button>
            </footer>
        </aside>

        <div v-if="activeView === 'chat'" class="chat-panel">
            <header class="topbar">
                <div class="model-name">
                    <span class="model-mark">J</span>
                    <span>JVS Agent</span>
                </div>
            </header>

            <section ref="conversationEl" class="conversation" :aria-busy="isStreaming || isLoadingHistory">
                <p v-if="isLoadingHistory" class="loading-history">
                    正在加载历史消息…
                </p>
                <div v-if="!isLoadingHistory && messages.length === 0" class="welcome">
                    <section class="device-overview" aria-labelledby="device-overview-title">
                        <div class="device-overview-header">
                            <p id="device-overview-title" class="eyebrow">
                                DEVICE OVERVIEW
                            </p>
                            <button type="button" :disabled="isLoadingDevices" @click="loadDevices">
                                {{isLoadingDevices ? "查询中…" : "查询设备列表"}}
                            </button>
                        </div>
                        <p v-if="deviceError" class="device-overview-error" role="alert">
                            {{ deviceError }}
                        </p>
                        <div v-else-if="deviceList" class="device-stats">
                            <div class="device-stat">
                                <strong>{{ deviceList.total }}</strong>
                                <span>设备总数</span>
                            </div>
                            <div class="device-stat online">
                                <strong>
                                    {{
                                        deviceList.items.filter(
                                            (device) =>
                                                device.deviceState === 1,
                                        ).length
                                    }}
                                </strong>
                                <span>在线设备数</span>
                            </div>
                            <div class="device-stat offline">
                                <strong>
                                    {{
                                        deviceList.items.filter(
                                            (device) =>
                                                device.deviceState === 0,
                                        ).length
                                    }}
                                </strong>
                                <span>离线设备数</span>
                            </div>
                        </div>
                        <p v-else-if="isLoadingDevices" class="device-overview-empty">
                            正在查询设备…
                        </p>
                        <p v-else class="device-overview-empty">
                            点击“查询设备列表”查看设备状态。
                        </p>
                    </section>

                    <section class="device-overview-line" aria-labelledby="device-overview-title"></section>
                    <p class="eyebrow">COMMAND CENTER</p>
                    <h2>需要处理哪台设备？</h2>
                    <p>查询状态、调整视频参数，或让 Agent 执行巡检。</p>
                    <div class="suggestions">
                        <button type="button" @click="input = '查看 @camera-001 的设备信息'">
                            查看 @camera-001 状态
                        </button>
                        <button type="button" @click="input = '巡检所有设备的在线状态'">
                            巡检所有设备
                        </button>
                        <button type="button" @click="input = '查看 @camera-001 的视频'">
                            查看 @camera-001 的视频
                        </button>
                    </div>
                </div>

                <article v-for="message in messages" :key="message.id" class="message" :class="message.role">
                    <div class="message-meta">
                        {{ message.role === "user" ? "操作员" : "JVS Agent" }}
                    </div>
                    <p v-if="message.role === 'user'" class="message-content">
                        {{ message.content }}
                    </p>
                    <template v-else>
                        <details v-if="message.reasoningContent" class="reasoning">
                            <summary :class="{ typing: message.status === 'streaming' }">
                                {{ message.status === "streaming" ? "正在思考" : "查看思考过程" }}
                            </summary>
                            <div class="reasoning-content">
                                {{ message.reasoningContent }}
                            </div>
                        </details>
                        <div v-if="message.videos?.length" class="video-list" aria-label="视频播放">
                            <VideoPlayer v-for="video in message.videos" :key="video.toolCallId" :video="video"/>
                        </div>
                        <details v-if="message.tools?.length" class="tool-process">
                            <summary>
                                {{ isToolLoading(message) ? "加载工具中" : "加载工具完成" }}
                            </summary>
                            <ul class="tool-list" aria-label="工具调用状态">
                                <li v-for="tool in message.tools" :key="tool.id" :class="tool.status">
                                    <span class="tool-status"></span>
                                    <span>{{ toolLabel(tool.name) }}</span>
                                    <small>{{ statusLabel(tool.status)}}
                                        <template v-if="tool.detail">
                                            · {{ tool.detail }}
                                        </template>
                                    </small>
                                </li>
                            </ul>
                        </details>
                        <div v-if="message.images?.length" class="snapshot-list" aria-label="巡检快照">
                            <figure v-for="snapshot in message.images" :key="snapshot.toolCallId" class="snapshot">
                                <img
                                    :src="snapshot.url"
                                    :alt="`设备 ${snapshot.deviceSn || '未知'} 的巡检快照`"
                                    title="双击查看大图"
                                    @dblclick="openSnapshotPreview(snapshot)"
                                />
                                <figcaption>
                                    巡检快照<template v-if="snapshot.deviceSn">
                                        · {{ snapshot.deviceSn }}</template>
                                </figcaption>
                            </figure>
                        </div>
                        <section
                            v-if="message.approval?.status === 'pending'"
                            class="approval-card"
                            role="alertdialog"
                            aria-labelledby="approval-title"
                        >
                            <p id="approval-title" class="approval-title">
                                需要确认：{{ message.approval.summary }}
                            </p>
                            <p class="approval-detail">
                                设备 SN：<strong>{{ message.approval.device_sn }}</strong>
                            </p>
                            <p class="approval-warning">
                                确认后设备将暂时离线，请确认是否继续。
                            </p>
                            <div class="approval-actions">
                                <button
                                    type="button"
                                    class="approval-cancel"
                                    @click="decideApproval(message, 'reject')"
                                >
                                    取消
                                </button>
                                <button
                                    type="button"
                                    class="approval-confirm"
                                    @click="decideApproval(message, 'approve')"
                                >
                                    确认重启
                                </button>
                            </div>
                        </section>
                        <p
                            v-else-if="message.approval?.status === 'executing'"
                            class="approval-status"
                        >
                            正在执行敏感操作…
                        </p>
                        <div v-if="message.content" class="message-content markdown-body" v-html="renderMarkdown(message.content)"></div>
                        <p v-else-if="message.status === 'streaming'" class="typing">
                            正在生成回复
                        </p>
                    </template>
                </article>
            </section>

            <div
                v-if="enlargedSnapshot"
                ref="snapshotPreviewEl"
                class="snapshot-preview-overlay"
                role="dialog"
                aria-modal="true"
                :aria-label="`设备 ${enlargedSnapshot.deviceSn || '未知'} 的巡检快照预览`"
                tabindex="-1"
                @click.self="closeSnapshotPreview"
                @keydown.esc="closeSnapshotPreview"
            >
                <button
                    type="button"
                    class="snapshot-preview-close"
                    aria-label="关闭图片预览"
                    title="关闭图片预览"
                    @click="closeSnapshotPreview"
                >
                    ×
                </button>
                <img
                    :src="enlargedSnapshot.url"
                    :alt="`设备 ${enlargedSnapshot.deviceSn || '未知'} 的巡检快照大图`"
                    title="双击关闭大图"
                    @dblclick="closeSnapshotPreview"
                />
            </div>

            <footer class="composer">
                <p v-if="error" class="error" role="alert">{{ error }}</p>
                <AgentComposer
                    v-model="input"
                    input-id="chat-input"
                    label="输入给 Agent 的消息"
                    placeholder="输入设备操作或问题…（输入 @ 可选择设备）"
                    :submit-label="isStreaming ? '处理中' : '发送消息'"
                    :device-list="deviceList"
                    :is-loading-devices="isLoadingDevices"
                    :device-error="deviceError"
                    :disabled="isStreaming || isLoadingHistory"
                    @submit="sendMessage"
                />
                <p class="composer-hint">JVS Agent 也可能会出错，请核查重要信息。</p>
            </footer>
        </div>

        <ScheduledTasks
            v-else-if="activeView === 'tasks'"
            :api-base-url="API_BASE_URL"
            :device-list="deviceList"
            :is-loading-devices="isLoadingDevices"
            :device-error="deviceError"
        />

        <AlarmMessages
            v-else
            :api-base-url="API_BASE_URL"
        />

        <OfflineAlertDialog
            v-if="currentOfflineAlert"
            :alert="currentOfflineAlert"
            @close="dismissOfflineAlert"
            @view="viewOfflineAlert"
        />
    </main>
</template>

<script setup lang="ts">
import {
    computed,
    nextTick,
    onBeforeUnmount,
    onMounted,
    reactive,
    ref,
    watch,
} from "vue";

import {
    readConversationId,
    streamChat,
    submitApprovalDecision as requestApprovalDecision,
} from "./composables/useChatStream";
import { logout as requestLogout } from "./composables/useAuth";
import {
    fetchConversationHistory,
    fetchConversations,
} from "./composables/useConversations";
import { fetchDevices } from "./composables/useDevices";
import { createOfflineAlertStream } from "./composables/useOfflineAlerts";
import AgentComposer from "./components/AgentComposer.vue";
import AlarmMessages from "./components/AlarmMessages.vue";
import OfflineAlertDialog from "./components/OfflineAlertDialog.vue";
import ScheduledTasks from "./components/ScheduledTasks.vue";
import VideoPlayer from "./components/VideoPlayer.vue";
import type {
    AlarmMessage,
    ChatMessage,
    ApprovalRequest,
    ConversationSummary,
    DeviceListResponse,
    SnapshotImage,
    StreamEvent,
    ToolCall,
} from "./types";
import { apiFetch } from "./utils/apiFetch";
import { createMessageId } from "./utils/messageId";
import { readVideoPlayer } from "./utils/videoPlayer";
import { renderMarkdown } from "./utils/renderMarkdown";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

const emit = defineEmits<{ logout: [] }>();

const activeView = ref<"chat" | "tasks" | "alarms">("chat");
const input = ref("");
const messages = ref<ChatMessage[]>([]);
const conversationId = ref<string | null>(null);
const conversations = ref<ConversationSummary[]>([]);
const isConversationHistoryExpanded = ref(true);
const isStreaming = ref(false);
const isLoadingHistory = ref(false);
const isLoadingConversations = ref(false);
const isLoadingDevices = ref(false);
const deviceList = ref<DeviceListResponse | null>(null);
const deviceError = ref("");
const error = ref("");
const conversationEl = ref<HTMLElement | null>(null);
const snapshotPreviewEl = ref<HTMLElement | null>(null);
const enlargedSnapshot = ref<SnapshotImage | null>(null);
const offlineAlerts = ref<AlarmMessage[]>([]);
const currentOfflineAlert = computed(() => offlineAlerts.value[0] ?? null);
const commitId = ref("");
const shortCommitId = computed(() =>
    commitId.value.length > 7 ? commitId.value.slice(0, 7) : commitId.value,
);
let activeRequest: AbortController | null = null;
let stopOfflineAlerts: (() => void) | null = null;
let scrollScheduled = false;

function toggleConversationHistory() {
    isConversationHistoryExpanded.value = !isConversationHistoryExpanded.value;
}

function showScheduledTasks() {
    activeView.value = "tasks";
}

function showAlarmMessages() {
    activeView.value = "alarms";
}

async function handleLogout() {
    try {
        await requestLogout();
    } finally {
        emit("logout");
    }
}

function dismissOfflineAlert() {
    offlineAlerts.value.shift();
}

function viewOfflineAlert() {
    activeView.value = "alarms";
    dismissOfflineAlert();
}

function scrollToLatest() {
    if (scrollScheduled) {
        return;
    }
    scrollScheduled = true;
    nextTick(() => {
        conversationEl.value?.scrollTo({
            top: conversationEl.value.scrollHeight,
        });
        scrollScheduled = false;
    });
}

watch(() => messages.value.length, scrollToLatest);
onBeforeUnmount(() => {
    document.body.classList.remove("authenticated-app");
    activeRequest?.abort();
    stopOfflineAlerts?.();
});
onMounted(() => {
    document.body.classList.add("authenticated-app");
    void loadConversations();
    void loadDevices();
    void loadServiceVersion();
    stopOfflineAlerts = createOfflineAlertStream(API_BASE_URL, (alert) => {
        offlineAlerts.value.push(alert);
    });
});

async function loadServiceVersion() {
    try {
        const response = await apiFetch(`${API_BASE_URL}/api/v1/version`);
        if (!response.ok) {
            return;
        }
        const data = (await response.json()) as { version?: string };
        commitId.value = String(data.version ?? "").trim();
    } catch {
        // 版本展示是增强信息，失败时保持隐藏，不影响聊天。
    }
}

function openSnapshotPreview(snapshot: SnapshotImage) {
    enlargedSnapshot.value = snapshot;
    nextTick(() => snapshotPreviewEl.value?.focus());
}

function closeSnapshotPreview() {
    enlargedSnapshot.value = null;
}

function toolLabel(name: string) {
    if (name === "inspect_device_scene") {
        return "抓图并识别现场";
    }
    if (name === "video_player") {
        return "播放视频";
    }
    if (name === "reboot_device") {
        return "重启设备";
    }
    return name.replaceAll("_", " ");
}

function readSnapshotImage(
    data: Record<string, unknown>,
    toolCallId: string,
): SnapshotImage | null {
    const url = String(data.image_url ?? "").trim();
    try {
        const parsedUrl = new URL(url);
        if (!["http:", "https:"].includes(parsedUrl.protocol)) {
            return null;
        }
    } catch {
        return null;
    }

    return {
        url,
        deviceSn: String(data.device_sn ?? ""),
        toolCallId,
    };
}

function isToolLoading(message: ChatMessage) {
    return message.tools?.some(
        (tool) => tool.status === "running" || tool.status === "waiting_approval",
    ) ?? false;
}

function statusLabel(status: ToolCall["status"]) {
    return {
        running: "执行中",
        waiting_approval: "等待确认",
        complete: "已完成",
        error: "失败",
    }[status];
}

function handleStreamEvent(
    assistantMessage: ChatMessage,
    { event, data }: StreamEvent,
) {
    const id = String(data.tool_call_id ?? "");
    const tool = assistantMessage.tools?.find((item) => item.id === id);

    if (event === "text") {
        assistantMessage.content += String(data.content ?? "");
    } else if (event === "reasoning") {
        assistantMessage.reasoningContent =
            (assistantMessage.reasoningContent ?? "") +
            String(data.reasoning_content ?? "");
    } else if (event === "tool_start") {
        assistantMessage.tools?.push({
            id,
            name: String(data.tool_name ?? "unknown_tool"),
            status: "running",
        });
    } else if (event === "approval_required") {
        const approval: ApprovalRequest = {
            approval_id: String(data.approval_id ?? ""),
            action: String(data.action ?? "sensitive_action"),
            tool_name: String(data.tool_name ?? ""),
            tool_call_id: id,
            device_sn: String(data.device_sn ?? ""),
            risk_level: String(data.risk_level ?? "high"),
            summary: String(data.summary ?? "敏感操作"),
            expires_at: String(data.expires_at ?? ""),
            status: "pending",
        };
        assistantMessage.approval = approval;
        assistantMessage.status = "waiting_approval";
        if (tool) {
            tool.status = "waiting_approval";
            tool.detail = "等待用户确认";
        }
    } else if (event === "snapshot") {
        const snapshot = readSnapshotImage(data, id);
        if (snapshot) {
            assistantMessage.images?.push(snapshot);
        }
    } else if (event === "video") {
        const video = readVideoPlayer(data, id);
        if (video) {
            assistantMessage.videos?.push(video);
        }
    } else if (event === "tool_complete" && tool) {
        tool.status = "complete";
        tool.detail = String(data.content ?? "");
    } else if (event === "tool_error" && tool) {
        tool.status = "error";
        tool.detail = String(data.error ?? "工具调用失败");
    } else if (event === "done") {
        const nextConversationId = readConversationId(data.conversation_id);
        if (nextConversationId) {
            conversationId.value = nextConversationId;
            assistantMessage.status = "complete";
            void loadConversations();
        } else {
            assistantMessage.status = "error";
            error.value = "服务端未返回有效的会话 ID";
        }
    } else if (event === "error") {
        assistantMessage.status = "error";
        if (assistantMessage.approval?.status === "executing") {
            assistantMessage.approval.status = "failed";
        }
        error.value = String(data.error ?? "Agent 请求失败");
    }
    scrollToLatest();
}

async function loadConversations() {
    isLoadingConversations.value = true;
    try {
        conversations.value = await fetchConversations(API_BASE_URL);
    } catch (requestError) {
        error.value =
            requestError instanceof Error
                ? requestError.message
                : "加载会话列表失败";
    } finally {
        isLoadingConversations.value = false;
    }
}

async function loadDevices() {
    isLoadingDevices.value = true;
    deviceError.value = "";
    try {
        deviceList.value = await fetchDevices(API_BASE_URL);
    } catch (requestError) {
        deviceError.value =
            requestError instanceof Error
                ? requestError.message
                : "查询设备列表失败";
    } finally {
        isLoadingDevices.value = false;
    }
}

async function selectConversation(selectedConversationId: string) {
    if (isStreaming.value || isLoadingHistory.value) {
        return;
    }

    // 从定时任务/报警等其他功能页点击当前会话时，会话 id 没变，
    // 但仍需要把视图切回对话页，否则会停留在原功能页。
    if (selectedConversationId === conversationId.value) {
        activeView.value = "chat";
        scrollToLatest();
        return;
    }

    error.value = "";
    activeView.value = "chat";
    isLoadingHistory.value = true;
    try {
        const history = await fetchConversationHistory(
            API_BASE_URL,
            selectedConversationId,
        );
        conversationId.value = history.conversation_id;
        messages.value = history.messages.map((message) => ({
            id: createMessageId(),
            role: message.role,
            content: message.content,
            status: "complete",
        }));
    } catch (requestError) {
        error.value =
            requestError instanceof Error
                ? requestError.message
                : "加载会话历史失败";
    } finally {
        isLoadingHistory.value = false;
        scrollToLatest();
    }
}

function startNewConversation() {
    if (isStreaming.value || isLoadingHistory.value) {
        return;
    }

    activeView.value = "chat";
    conversationId.value = null;
    messages.value = [];
    error.value = "";
}

async function sendMessage(submittedMessage: string) {
    const displayMessage = input.value.trim();
    const message = submittedMessage.trim();
    if (!message || isStreaming.value || isLoadingHistory.value) {
        return;
    }

    error.value = "";
    input.value = "";
    messages.value.push({
        id: createMessageId(),
        role: "user",
        content: displayMessage || message,
    });
    const assistantMessage = reactive<ChatMessage>({
        id: createMessageId(),
        role: "assistant",
        content: "",
        tools: [],
        images: [],
        videos: [],
        status: "streaming",
    });
    messages.value.push(assistantMessage);
    isStreaming.value = true;
    activeRequest = new AbortController();

    try {
        await streamChat({
            apiBaseUrl: API_BASE_URL,
            message,
            conversationId: conversationId.value,
            signal: activeRequest.signal,
            onEvent: (event) => handleStreamEvent(assistantMessage, event),
        });
    } catch (requestError) {
        if (
            requestError instanceof DOMException &&
            requestError.name === "AbortError"
        ) {
            assistantMessage.status = "complete";
        } else {
            assistantMessage.status = "error";
            error.value =
                requestError instanceof Error
                    ? requestError.message
                    : "网络连接失败";
        }
    } finally {
        activeRequest = null;
        isStreaming.value = false;
        scrollToLatest();
    }
}

async function decideApproval(
    message: ChatMessage,
    decision: "approve" | "reject",
) {
    const approval = message.approval;
    if (!approval || approval.status !== "pending" || isStreaming.value) {
        return;
    }

    error.value = "";
    approval.status = "executing";
    const tool = message.tools?.find(
        (item) => item.id === approval.tool_call_id,
    );
    if (tool) {
        tool.status = "running";
        tool.detail = decision === "approve" ? "正在下发指令" : "正在取消操作";
    }

    isStreaming.value = true;
    activeRequest = new AbortController();
    try {
        await requestApprovalDecision({
            apiBaseUrl: API_BASE_URL,
            approvalId: approval.approval_id,
            decision,
            deviceSn: approval.device_sn,
            signal: activeRequest.signal,
            onEvent: (event) => handleStreamEvent(message, event),
        });
    } catch (requestError) {
        if (
            requestError instanceof DOMException &&
            requestError.name === "AbortError"
        ) {
            approval.status = "failed";
        } else {
            approval.status = "failed";
            message.status = "error";
            error.value =
                requestError instanceof Error
                    ? requestError.message
                    : "审批请求失败";
        }
    } finally {
        if (approval.status === "executing") {
            approval.status = decision === "reject" ? "rejected" : "completed";
        }
        activeRequest = null;
        isStreaming.value = false;
        scrollToLatest();
    }
}
</script>
