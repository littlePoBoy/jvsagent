import { afterEach, describe, expect, it, vi } from "vitest";

import { createMessageId } from "./messageId";

afterEach(() => {
    vi.unstubAllGlobals();
});

describe("createMessageId", () => {
    it("优先使用 crypto.randomUUID", () => {
        vi.stubGlobal("crypto", {
            randomUUID: () => "uuid-from-crypto",
        });

        expect(createMessageId()).toBe("uuid-from-crypto");
    });

    it("非安全上下文下使用 fallback", () => {
        vi.stubGlobal("crypto", {});

        expect(createMessageId()).toMatch(/^msg-\d+-[0-9a-z]+$/);
    });
});
