<template>
    <form class="composer-form" @submit.prevent="submitComposer">
        <label class="sr-only" :for="inputId">{{ label }}</label>
        <div
            v-if="isMentionMenuVisible && mentionSuggestions"
            :id="mentionMenuId"
            ref="mentionMenuEl"
            class="mention-menu"
            :class="{ 'mention-menu-below': mentionMenuPlacement === 'below' }"
            :style="{ '--mention-menu-max-height': `${mentionMenuMaxHeight}px` }"
            role="listbox"
            aria-label="设备联想"
        >
            <p v-if="isLoadingDevices && !deviceList" class="mention-empty">
                正在加载设备…
            </p>
            <p v-else-if="mentionDevices.length === 0" class="mention-empty">
                {{ deviceError || "没有匹配的设备" }}
            </p>
            <template v-else>
                <section v-for="group in mentionSuggestions.groups" :key="group.label">
                    <p class="mention-group" :class="{ online: group.online }">
                        <span></span>
                        {{ group.label }}
                    </p>
                    <button
                        v-for="device in group.devices"
                        :id="`${inputId}-mention-option-${mentionOptionIndex(device)}`"
                        :key="String(device.deviceSn)"
                        type="button"
                        role="option"
                        class="mention-option"
                        :class="{ selected: mentionDevices[selectedMentionIndex] === device }"
                        :aria-selected="mentionDevices[selectedMentionIndex] === device"
                        @mousedown.prevent
                        @click="selectMention(device)"
                    >
                        <span class="mention-device-name">
                            {{ device.deviceName || device.deviceSn }}
                        </span>
                        <span class="mention-device-sn">
                            SN：{{ device.deviceSn }}
                        </span>
                    </button>
                </section>
            </template>
        </div>
        <textarea
            :id="inputId"
            ref="inputEl"
            v-model="draft"
            :disabled="disabled"
            :aria-expanded="isMentionMenuVisible && Boolean(mentionSuggestions)"
            :aria-controls="mentionMenuId"
            :placeholder="placeholder"
            rows="1"
            @blur="closeMentionMenu"
            @input="resizeTextarea"
            @keydown="handleComposerKeydown"
        ></textarea>
        <button
            type="submit"
            class="send-button"
            :disabled="disabled || !draft.trim()"
            :aria-label="submitLabel"
        >
            <span aria-hidden="true">↑</span>
        </button>
    </form>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

import type { DeviceListResponse } from "../types";
import {
    getDeviceMentionSuggestions,
    replaceDeviceMentionsWithSn,
} from "../utils/deviceMentions";

interface Props {
    inputId: string;
    label: string;
    placeholder: string;
    submitLabel: string;
    deviceList: DeviceListResponse | null;
    isLoadingDevices: boolean;
    deviceError: string;
    disabled?: boolean;
}

const props = withDefaults(defineProps<Props>(), {
    disabled: false,
});

const emit = defineEmits<{
    submit: [message: string];
}>();

const draft = defineModel<string>({ required: true });
const inputEl = ref<HTMLTextAreaElement | null>(null);
const mentionMenuEl = ref<HTMLElement | null>(null);
const selectedMentionIndex = ref(0);
const isMentionMenuVisible = ref(true);
const mentionMenuPlacement = ref<"above" | "below">("above");
const mentionMenuMaxHeight = ref(300);
const mentionMenuId = `${props.inputId}-mention-menu`;
const mentionSuggestions = computed(() =>
    getDeviceMentionSuggestions(draft.value, props.deviceList?.items ?? []),
);
const mentionDevices = computed(
    () => mentionSuggestions.value?.groups.flatMap((group) => group.devices) ?? [],
);

watch(mentionSuggestions, async () => {
    isMentionMenuVisible.value = true;
    selectedMentionIndex.value = 0;
    await nextTick();
    updateMentionMenuPlacement();
});

watch(draft, async () => {
    await nextTick();
    resizeTextarea();
});

function resizeTextarea() {
    const textarea = inputEl.value;
    if (!textarea) {
        return;
    }

    textarea.style.height = "auto";
    textarea.style.height = `${textarea.scrollHeight}px`;
}

function updateMentionMenuPlacement() {
    const menu = mentionMenuEl.value;
    const form = inputEl.value?.form;
    if (!menu || !form) {
        return;
    }

    const formRect = form.getBoundingClientRect();
    const margin = 9;
    const availableAbove = formRect.top - margin;
    const availableBelow = window.innerHeight - formRect.bottom - margin;

    mentionMenuPlacement.value =
        availableBelow >= availableAbove ? "below" : "above";
    mentionMenuMaxHeight.value = Math.max(
        0,
        Math.floor(
            Math.min(
                menu.scrollHeight,
                mentionMenuPlacement.value === "below"
                    ? availableBelow
                    : availableAbove,
            ),
        ),
    );
}

onMounted(() => {
    resizeTextarea();
    window.addEventListener("resize", updateMentionMenuPlacement);
    window.addEventListener("resize", resizeTextarea);
});

onBeforeUnmount(() => {
    window.removeEventListener("resize", updateMentionMenuPlacement);
    window.removeEventListener("resize", resizeTextarea);
});

function mentionOptionIndex(device: DeviceListResponse["items"][number]) {
    return mentionDevices.value.indexOf(device);
}

function moveMentionSelection(offset: number) {
    const count = mentionDevices.value.length;
    if (count === 0) {
        return;
    }

    selectedMentionIndex.value =
        (selectedMentionIndex.value + offset + count) % count;
    nextTick(() => {
        if (selectedMentionIndex.value === 0) {
            mentionMenuEl.value?.scrollTo({ top: 0, behavior: "smooth" });
            return;
        }
        mentionMenuEl.value
            ?.querySelector<HTMLElement>(".mention-option.selected")
            ?.scrollIntoView({ block: "nearest" });
    });
}

function selectMention(device: DeviceListResponse["items"][number]) {
    const suggestions = mentionSuggestions.value;
    if (!suggestions) {
        return;
    }

    const deviceSn = String(device.deviceSn ?? "").trim();
    const deviceName = String(device.deviceName ?? "").trim() || deviceSn;
    if (!deviceName) {
        return;
    }

    draft.value = `${draft.value.slice(0, suggestions.start)}@${deviceName} `;
    isMentionMenuVisible.value = false;
    nextTick(() => {
        inputEl.value?.focus();
        inputEl.value?.setSelectionRange(draft.value.length, draft.value.length);
    });
}

function submitComposer() {
    emit(
        "submit",
        replaceDeviceMentionsWithSn(
            draft.value,
            props.deviceList?.items ?? [],
        ),
    );
}

function handleComposerKeydown(event: KeyboardEvent) {
    const suggestions = mentionSuggestions.value;
    const canSelect =
        isMentionMenuVisible.value && mentionDevices.value.length > 0;

    if (event.key === "Escape" && suggestions) {
        event.preventDefault();
        isMentionMenuVisible.value = false;
        return;
    }
    if (canSelect && event.key === "ArrowDown") {
        event.preventDefault();
        moveMentionSelection(1);
        return;
    }
    if (canSelect && event.key === "ArrowUp") {
        event.preventDefault();
        moveMentionSelection(-1);
        return;
    }
    if (
        canSelect &&
        (event.key === "Enter" || event.key === "Tab") &&
        !event.shiftKey
    ) {
        event.preventDefault();
        selectMention(mentionDevices.value[selectedMentionIndex.value]);
        return;
    }
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        submitComposer();
    }
}

function closeMentionMenu() {
    if (mentionSuggestions.value) {
        isMentionMenuVisible.value = false;
    }
}

function focusAtEnd() {
    inputEl.value?.focus();
    inputEl.value?.setSelectionRange(draft.value.length, draft.value.length);
}

defineExpose({ focusAtEnd });
</script>
