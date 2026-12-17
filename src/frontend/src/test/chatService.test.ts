import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../services/api";
import { sendChatMessage } from "../services/chatService";

describe("sendChatMessage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("returns a grounded answer and its sources", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      JSON.stringify({
        answer: "Remote work is allowed [1].",
        found: true,
        sources: [{
          number: 1,
          id: "doc-1",
          title: "Remote Work Policy",
          source: "data/markdown/policy.md",
          record_type: "document",
          chunk_index: 0,
          url: "https://example.test/policy",
        }],
      }),
      { headers: { "Content-Type": "application/json" } },
    )));
    const answers: string[] = [];
    const sourceSets: unknown[] = [];

    await sendChatMessage("A valid ticket description.", {
      signal: new AbortController().signal,
      token: "test-token",
      onToken: (answer) => answers.push(answer),
      onSources: (sources) => sourceSets.push(sources),
    });

    expect(answers).toEqual(["Remote work is allowed [1]."]);
    expect(sourceSets).toHaveLength(1);
    expect(sourceSets[0]).toEqual([
      expect.objectContaining({ number: 1, title: "Remote Work Policy" }),
    ]);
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
      onSources: vi.fn(),
    })).rejects.toMatchObject({
      message: "LLM service is not configured.",
      kind: "server",
      status: 503,
    } satisfies Partial<ApiError>);
  });

  it("reports an invalid JSON response", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("not-json")));

    await expect(sendChatMessage("A valid ticket description.", {
      signal: new AbortController().signal,
      token: "test-token",
      onToken: vi.fn(),
      onSources: vi.fn(),
    })).rejects.toMatchObject({ kind: "network" });
  });
});
