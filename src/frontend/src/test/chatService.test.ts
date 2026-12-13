import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../services/api";
import { sendChatMessage } from "../services/chatService";

describe("sendChatMessage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("decodes token events incrementally", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      'event: token\ndata: "Hello "\n\nevent: token\ndata: "Atlas"\n\nevent: done\ndata: ""\n\n',
      { headers: { "Content-Type": "text/event-stream" } },
    )));
    const tokens: string[] = [];

    await sendChatMessage("A valid ticket description.", {
      signal: new AbortController().signal,
      token: "test-token",
      onToken: (token) => tokens.push(token),
    });

    expect(tokens).toEqual(["Hello ", "Atlas"]);
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({
        headers: expect.objectContaining({
          Authorization: "Bearer test-token",
        }),
      }),
    );
  });

  it("uses API detail for typed 4xx and 5xx failures", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ detail: "LLM service is not configured." }),
      { status: 503, headers: { "Content-Type": "application/json" } },
    )));

    await expect(sendChatMessage("A valid ticket description.", {
      signal: new AbortController().signal,
      token: "test-token",
      onToken: vi.fn(),
    })).rejects.toMatchObject({
      message: "LLM service is not configured.",
      kind: "server",
      status: 503,
    } satisfies Partial<ApiError>);
  });

  it("reports a dropped stream while retaining already delivered tokens", async () => {
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(new TextEncoder().encode('event: token\ndata: "Partial"\n\n'));
        controller.close();
      },
    });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(stream)));
    const tokens: string[] = [];

    await expect(sendChatMessage("A valid ticket description.", {
      signal: new AbortController().signal,
      token: "test-token",
      onToken: (token) => tokens.push(token),
    })).rejects.toMatchObject({ kind: "network" });
    expect(tokens).toEqual(["Partial"]);
  });
});
