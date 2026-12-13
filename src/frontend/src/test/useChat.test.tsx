import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useChat } from "../hooks/useChat";
import { sendChatMessage } from "../services/chatService";

vi.mock("../services/chatService", () => ({
  sendChatMessage: vi.fn(),
}));

const mockedSendChatMessage = vi.mocked(sendChatMessage);

describe("useChat", () => {
  beforeEach(() => {
    mockedSendChatMessage.mockReset();
  });

  it("adds a user message and assistant reply", async () => {
    mockedSendChatMessage.mockResolvedValue({
      content: "The login issue is summarized.",
    });
    const { result } = renderHook(() => useChat());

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

  it("shows optimistic state while sending", async () => {
    let resolveReply: ((reply: { content: string }) => void) | undefined;
    mockedSendChatMessage.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveReply = resolve;
        }),
    );
    const { result } = renderHook(() => useChat());

    let sendPromise = Promise.resolve();
    act(() => {
      sendPromise = result.current.sendMessage("Login failure after reset");
    });

    expect(result.current.isTyping).toBe(true);
    expect(result.current.messages).toHaveLength(2);
    expect(result.current.messages[1].role).toBe("user");

    await act(async () => {
      resolveReply?.({ content: "The login issue is summarized." });
      await sendPromise;
    });

    expect(result.current.isTyping).toBe(false);
    expect(result.current.messages).toHaveLength(3);
  });

  it("rolls back an optimistic message and exposes the failure", async () => {
    mockedSendChatMessage.mockRejectedValue(new Error("Network unavailable"));
    const { result } = renderHook(() => useChat());

    await act(async () => {
      await result.current.sendMessage("Login failure after reset");
    });

    expect(result.current.messages).toHaveLength(1);
    expect(result.current.error).toBe("Network unavailable");
    expect(result.current.isTyping).toBe(false);
  });

  it("ignores empty messages", async () => {
    const { result } = renderHook(() => useChat());

    await act(async () => {
      await result.current.sendMessage("   ");
    });

    expect(result.current.messages).toHaveLength(1);
    expect(mockedSendChatMessage).not.toHaveBeenCalled();
  });

  it("rejects input longer than the API limit", async () => {
    const { result } = renderHook(() => useChat());

    await act(async () => {
      await result.current.sendMessage("a".repeat(20001));
    });

    expect(result.current.error).toBe(
      "Message must be between 10 and 20,000 characters.",
    );
    expect(result.current.messages).toHaveLength(1);
    expect(mockedSendChatMessage).not.toHaveBeenCalled();
  });

  it("ignores a pending reply after clearing the conversation", async () => {
    let resolveReply: ((reply: { content: string }) => void) | undefined;
    mockedSendChatMessage.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveReply = resolve;
        }),
    );
    const { result } = renderHook(() => useChat());

    let sendPromise = Promise.resolve();
    act(() => {
      sendPromise = result.current.sendMessage("Analyze this ticket carefully");
    });
    act(() => result.current.clearMessages());

    await act(async () => {
      resolveReply?.({ content: "This reply should be discarded." });
      await sendPromise;
    });

    expect(result.current.messages).toHaveLength(1);
    expect(result.current.error).toBeNull();
    expect(result.current.isTyping).toBe(false);
  });
});
