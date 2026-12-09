// crypto.randomUUID 仅在安全上下文（HTTPS/localhost）可用。
export function createMessageId(): string {
    if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
        return crypto.randomUUID();
    }

    return `msg-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}
