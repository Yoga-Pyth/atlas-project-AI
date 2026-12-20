import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ReactNode } from "react";

import { useChat } from "../hooks/useChat";
import { ApiError } from "../services/api";
import { clearChatMemory, sendChatMessage } from "../services/chatService";

vi.mock("../services/chatService", () => ({
  sendChatMessage: vi.fn(),
  clearChatMemory: vi.fn(),
}));
vi.mock("../auth/AuthProvider", () => ({
  useAuth: () => ({ token: "test-token" }),
}));

const mockedSendChatMessage = vi.mocked(sendChatMessage);
const mockedClearChatMemory = vi.mocked(clearChatMemory);

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}

describe("useChat", () => {
  beforeEach(() => {
    mockedSendChatMessage.mockReset();
    mockedClearChatMemory.mockReset();
    mockedClearChatMemory.mockResolvedValue(undefined);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
  });

  it("adds a user message and assistant reply", async () => {
    mockedSendChatMessage.mockImplementation(async (_text, { onToken }) => {
      onToken("The login issue is summarized.");
    });

    const { result } = renderHook(() => useChat(), { wrapper: createWrapper() });

    await act(async () => {
      await result.current.sendMessage("Login failure after reset");
    });

    await waitFor(() => expect(result.current.isTyping).toBe(false));
    expect(result.current.messages).toHaveLength(3);
    expect(result.current.messages[1].role).toBe("user");
    expect(result.current.messages[2].content).toBe(
      "The login issue is summarized.",
    );
  });

  it("adds live agent decisions to the assistant message", async () => {
    const decision = {
      step: 1,
      thought: "Search the knowledge base.",
      action: "knowledge_search" as const,
      action_input: "remote work",
      observation: "A policy was found.",
      prompt_tokens: 10,
      completion_tokens: 5,
      total_tokens: 15,
      estimated_cost_usd: 0.001,
    };
    mockedSendChatMessage.mockImplementation(
      async (_text, { onTrace }) => {
        onTrace?.(decision);
      },
    );
    const { result } = renderHook(() => useChat(), { wrapper: createWrapper() });

    await act(async () => {
      await result.current.sendMessage("How does remote work work?");
    });

    expect(result.current.messages[2].trace).toEqual([decision]);
  });

  it("adds live graph progress to the assistant message", async () => {
    const graphEvent = {
      node: "execute_tool" as const,
      status: "retrying" as const,
      step: 1,
      detail: "Retrying the failed tool.",
    };
    mockedSendChatMessage.mockImplementation(
      async (_text, { onGraph }) => {
        onGraph?.(graphEvent);
      },
    );
    const { result } = renderHook(() => useChat(), { wrapper: createWrapper() });

    await act(async () => {
      await result.current.sendMessage("Run the graph.");
    });

    expect(result.current.messages[2].graphEvents).toEqual([graphEvent]);
  });

  it("resumes an approval gate with the selected decision", async () => {
    const approvalRequest = {
      thread_id: "approval-test",
      action: "external_write",
      target: "ticket:1001",
      summary: "Update ticket 1001 status.",
      reason: "The Resolver proposed a consequential write.",
      payload: { target: "ticket:1001" },
    };
    mockedSendChatMessage.mockImplementation(
      async (_text, { onApproval, approval }) => {
        if (approval === undefined) {
          onApproval?.(approvalRequest);
        }
      },
    );
    const { result } = renderHook(() => useChat(), { wrapper: createWrapper() });

    await act(async () => {
      await result.current.sendMessage("Update ticket 1001 status.");
    });
    act(() => {
      result.current.respondToApproval(true);
    });

    await waitFor(() => expect(mockedSendChatMessage).toHaveBeenCalledTimes(2));
    expect(mockedSendChatMessage.mock.calls[1][1].approval).toBe(true);
  });

  it("shows optimistic state while sending", async () => {
    let resolveReply: (() => void) | undefined;
    mockedSendChatMessage.mockImplementation(
      (_text, { onToken }) =>
        new Promise((resolve) => {
          resolveReply = () => {
            onToken("The login issue is summarized.");
            resolve();
          };
        }),
    );
    const { result } = renderHook(() => useChat(), { wrapper: createWrapper() });

    let sendPromise = Promise.resolve();
    act(() => {
      sendPromise = result.current.sendMessage("Login failure after reset");
    });

    expect(result.current.isTyping).toBe(true);
    expect(result.current.messages).toHaveLength(3);
    expect(result.current.messages[1].role).toBe("user");
    expect(result.current.messages[2].content).toBe("");

    await waitFor(() => expect(resolveReply).toBeDefined());
    await act(async () => {
      resolveReply?.();
      await sendPromise;
    });

    expect(result.current.isTyping).toBe(false);
    expect(result.current.messages).toHaveLength(3);
    expect(result.current.messages[2].content).toBe("The login issue is summarized.");
  });

  it("rolls back an optimistic message and exposes the failure", async () => {
    mockedSendChatMessage.mockRejectedValue(
      new ApiError("Network unavailable", "network"),
    );
    const { result } = renderHook(() => useChat(), { wrapper: createWrapper() });

    await act(async () => {
      await result.current.sendMessage("Login failure after reset");
    });

    expect(result.current.messages).toHaveLength(2);
    expect(result.current.messages[1].role).toBe("user");
    expect(result.current.error).toBe("Network error: Network unavailable");
    expect(result.current.isTyping).toBe(false);
  });

  it("ignores empty messages", async () => {
    const { result } = renderHook(() => useChat(), { wrapper: createWrapper() });

    await act(async () => {
      await result.current.sendMessage("   ");
    });

    expect(result.current.messages).toHaveLength(1);
    expect(mockedSendChatMessage).not.toHaveBeenCalled();
  });

  it("rejects input longer than the API limit", async () => {
    const { result } = renderHook(() => useChat(), { wrapper: createWrapper() });

    await act(async () => {
      await result.current.sendMessage("a".repeat(20001));
    });

    expect(result.current.error).toBe(
      "Message must be between 10 and 20,000 characters.",
    );
    expect(result.current.messages).toHaveLength(1);
    expect(mockedSendChatMessage).not.toHaveBeenCalled();
  });

  it("aborts a pending reply when clearing the conversation", async () => {
    let requestSignal: AbortSignal | undefined;
    mockedSendChatMessage.mockImplementation(
      (_text, { signal }) =>
        new Promise((_, reject) => {
          requestSignal = signal;
          signal.addEventListener("abort", () => {
            reject(new DOMException("Aborted", "AbortError"));
          });
        }),
    );
    const { result } = renderHook(() => useChat(), { wrapper: createWrapper() });

    let sendPromise = Promise.resolve();
    act(() => {
      sendPromise = result.current.sendMessage("Analyze this ticket carefully");
    });
    await waitFor(() => expect(requestSignal).toBeDefined());
    await act(async () => {
      await result.current.clearMessages();
      await sendPromise;
    });

    expect(result.current.messages).toHaveLength(1);
    expect(result.current.error).toBeNull();
    expect(result.current.isTyping).toBe(false);
  });
});
