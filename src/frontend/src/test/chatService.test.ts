import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../services/api";
import { sendChatMessage } from "../services/chatService";

describe("sendChatMessage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("returns a grounded answer and its sources", async () => {
    const answer = "Remote work is allowed [1].";
    const sources = [{
      number: 1,
      id: "doc-1",
      title: "Remote Work Policy",
      source: "data/markdown/policy.md",
      record_type: "document",
      chunk_index: 0,
      url: "https://example.test/policy",
    }];
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      `event: token\ndata: ${JSON.stringify(answer)}\n\n`
      + `event: done\ndata: ${JSON.stringify({
        answer,
        found: true,
        sources,
      })}\n\n`,
      { headers: { "Content-Type": "text/event-stream" } },
    )));
    const answers: string[] = [];
    const sourceSets: unknown[] = [];

    await sendChatMessage("A valid ticket description.", {
      signal: new AbortController().signal,
      token: "test-token",
      onToken: (answer) => answers.push(answer),
      onSources: (sources) => sourceSets.push(sources),
    });

    expect(answers).toEqual([answer]);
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

  it("streams agent decisions before the final answer", async () => {
    const decision = {
      step: 1,
      thought: "Search the knowledge base.",
      action: "knowledge_search",
      action_input: "remote work",
      observation: "A relevant policy was found.",
      prompt_tokens: 10,
      completion_tokens: 5,
      total_tokens: 15,
      estimated_cost_usd: 0.001,
    };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      `event: trace\ndata: ${JSON.stringify(decision)}\n\n`
      + `event: done\ndata: ${JSON.stringify({
        answer: "Remote work is allowed [1].",
        found: true,
        sources: [],
        decision_log: [decision],
        status: "completed",
      })}\n\n`,
      { headers: { "Content-Type": "text/event-stream" } },
    )));
    const traces: unknown[] = [];
    const graphEvents: unknown[] = [];

    await sendChatMessage("How does remote work work?", {
      signal: new AbortController().signal,
      token: "test-token",
      onToken: vi.fn(),
      onSources: vi.fn(),
      onTrace: (item) => traces.push(item),
      onGraph: (item) => graphEvents.push(item),
    });

    expect(traces).toEqual([decision]);
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      expect.stringContaining("/agent/stream"),
      expect.any(Object),
    );
  });

  it("streams graph progress events", async () => {
    const graphEvent = {
      node: "execute_tool",
      status: "retrying",
      step: 1,
      detail: "Retrying the failed tool.",
    };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      `event: graph\ndata: ${JSON.stringify(graphEvent)}\n\n`
      + `event: done\ndata: ${JSON.stringify({
        answer: "Done.",
        found: true,
        sources: [],
        status: "completed",
      })}\n\n`,
      { headers: { "Content-Type": "text/event-stream" } },
    )));
    const events: unknown[] = [];

    await sendChatMessage("Run the graph.", {
      signal: new AbortController().signal,
      token: "test-token",
      onToken: vi.fn(),
      onSources: vi.fn(),
      onGraph: (item) => events.push(item),
    });

    expect(events).toEqual([graphEvent]);
  });

  it("streams approval requests and resumes with a decision", async () => {
    const request = {
      thread_id: "approval-test",
      action: "external_write",
      target: "ticket:1001",
      summary: "Update ticket 1001 status.",
      reason: "The Resolver proposed a consequential write.",
      payload: { target: "ticket:1001" },
    };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      `event: approval\ndata: ${JSON.stringify(request)}\n\n`
      + `event: done\ndata: ${JSON.stringify({
        answer: "Approval required.",
        found: false,
        sources: [],
        status: "awaiting_approval",
      })}\n\n`,
      { headers: { "Content-Type": "text/event-stream" } },
    )));
    const requests: unknown[] = [];

    await sendChatMessage("Update ticket 1001 status.", {
      signal: new AbortController().signal,
      token: "test-token",
      onToken: vi.fn(),
      onSources: vi.fn(),
      onApproval: (item) => requests.push(item),
    });

    expect(requests).toEqual([request]);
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
