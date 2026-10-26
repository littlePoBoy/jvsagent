<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from "vue";

import type {
    JWebPlayerInstance,
    VideoPlayerRecord,
} from "../types";

const props = defineProps<{ video: VideoPlayerRecord }>();

const containerEl = ref<HTMLElement | null>(null);
const errorMessage = ref("");
const isPlayerReady = ref(false);
let player: JWebPlayerInstance | null = null;
let codecTimeout: ReturnType<typeof setTimeout> | null = null;
let disposed = false;

function toggleFullscreen() {
    player?.FullScreen();
}

function describeError(value: unknown): string {
    if (typeof value === "string") {
        return value;
    }
    if (value instanceof Error) {
        return value.message;
    }
    if (value && typeof value === "object" && "message" in value) {
        return String((value as { message: unknown }).message);
    }
    return "视频播放失败";
}

function waitForCodec(webPlayer: JWebPlayerInstance): Promise<void> {
    return new Promise((resolve, reject) => {
        webPlayer.once("codec_loaded", () => {
            if (codecTimeout !== null) {
                clearTimeout(codecTimeout);
                codecTimeout = null;
            }
            resolve();
        });
        codecTimeout = setTimeout(() => {
            codecTimeout = null;
            reject(new Error("视频解码器加载超时"));
        }, 15_000);
    });
}

onMounted(async () => {
    const WebPlayer = window.JWebPlayer;
    const container = containerEl.value;
    if (!WebPlayer || !container) {
        errorMessage.value = "视频播放组件未加载";
        return;
    }

    try {
        const activePlayer: JWebPlayerInstance = new WebPlayer({
            container,
            prefixPath: "/websdk/",
        });
        player = activePlayer;

        activePlayer.on("live_failed", (message) => {
            errorMessage.value = describeError(message);
        });
        activePlayer.on("vod_failed", (message) => {
            errorMessage.value = describeError(message);
        });

        await waitForCodec(activePlayer);
        if (disposed) {
            return;
        }

        await activePlayer.Play({
            url: props.video.playUrl,
            deviceName: props.video.deviceSn || "未命名设备",
        });
        if (!disposed) {
            isPlayerReady.value = true;
        }
    } catch (error) {
        if (!disposed) {
            errorMessage.value = describeError(error);
        }
    }
});

onBeforeUnmount(() => {
    disposed = true;
    if (codecTimeout !== null) {
        clearTimeout(codecTimeout);
        codecTimeout = null;
    }
    if (!player) {
        return;
    }
    player.Stop();
    void player.Destroy();
    player = null;
});
</script>

<template>
    <section class="video-player-card">
        <header class="video-player-header">
            <strong>
                {{ video.mode === "live" ? "实时画面" : "录像回放" }}
            </strong>
            <span>
                {{ video.deviceSn || "未知设备" }} · 通道 {{ video.channelId }}
            </span>
        </header>
        <div class="video-player-stage">
            <div ref="containerEl" class="video-player-container" aria-label="视频播放画面">
            </div>
            <button
                v-if="isPlayerReady"
                type="button"
                class="video-fullscreen-button"
                aria-label="全屏或退出全屏"
                title="全屏或退出全屏"
                @click="toggleFullscreen"
            >
                <span aria-hidden="true">⛶</span>
            </button>
        </div>
        <p v-if="errorMessage" class="video-player-error" role="alert">
            {{ errorMessage }}
        </p>
    </section>
</template>
