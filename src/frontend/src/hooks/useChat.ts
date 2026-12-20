import { useCallback, useEffect, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { clearChatMemory, sendChatMessage } from "../services/chatService";
import { ApiError } from "../services/api";
import type {
  AgentApprovalRequest,
  AgentDecision,
  AgentGraphEvent,
  ChatMessage,
  SourceCitation,
} from "../types/chat";
import { useAuth } from "../auth/AuthProvider";

function createMessage(
  role: ChatMessage["role"],
  content: string,
  id?: string,
): ChatMessage {
  return {
    id: id ?? `${role}-${Date.now()}-${Math.random().toString(36).slice(2)}`,
    role,
    content,
    timestamp: new Intl.DateTimeFormat(undefined, {
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date()),
  };
}

function createConversationId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `conversation-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

export function useChat() {
  const [messages, setMessages] = useState<ChatMessage[]>([
    createMessage(
      "assistant",
      "Hello! I am Atlas Copilot. How can I help you today?",
    ),
  ]);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState("Ready");
  const mountedRef = useRef(true);
  const activeRequestRef = useRef(0);
  const controllerRef = useRef<AbortController | null>(null);
  const lastPromptRef = useRef<string | null>(null);
  const firstTokenLatencyRef = useRef<number | null>(null);
  const conversationIdRef = useRef(createConversationId());
  const queryClient = useQueryClient();
  const { token } = useAuth();
  const { mutateAsync, isPending, reset: resetMutation } = useMutation({
    mutationFn: ({ text, signal, token, conversationId, approval, onToken, onSources, onTrace, onGraph, onApproval }: {
      text: string;
      signal: AbortSignal;
      token: string;
      conversationId: string;
      approval?: boolean;
      onToken: (token: string) => void;
      onSources: (sources: SourceCitation[]) => void;
      onTrace: (decision: AgentDecision) => void;
      onGraph: (event: AgentGraphEvent) => void;
      onApproval: (request: AgentApprovalRequest) => void;
    }) => sendChatMessage(text, {
      signal,
      token,
      conversationId,
      onToken,
      onSources,
      onTrace,
      onGraph,
      onApproval,
      approval,
    }),
    retry: false,
  });
  const isTyping = isPending;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      activeRequestRef.current += 1;
      controllerRef.current?.abort();
    };
  }, []);

  const startMessage = useCallback(async (
    text: string,
    isRetry = false,
    approval?: boolean,
  ) => {
    const trimmedText = text.trim();
    if (!trimmedText) {
      return;
    }
    if (trimmedText.length < 10 || trimmedText.length > 20000) {
      setError("Message must be between 10 and 20,000 characters.");
      return;
    }
    if (controllerRef.current) {
      return;
    }
    if (!token) {
      setError("Sign in to send a message.");
      return;
    }

    const assistantId = `assistant-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    const requestId = ++activeRequestRef.current;
    const requestStartedAt = performance.now();
    const controller = new AbortController();
    controllerRef.current = controller;
    lastPromptRef.current = trimmedText;
    firstTokenLatencyRef.current = null;
    setError(null);
    setStatus("Connecting");
    setMessages((current) => [
      ...current,
      ...(isRetry ? [] : [createMessage("user", trimmedText)]),
      createMessage("assistant", "", assistantId),
    ]);

    try {
      await mutateAsync({
        text: trimmedText,
        signal: controller.signal,
        token,
        conversationId: conversationIdRef.current,
        approval,
        onToken: (token) => {
          if (!mountedRef.current || activeRequestRef.current !== requestId) {
            return;
          }
          if (firstTokenLatencyRef.current === null) {
            firstTokenLatencyRef.current = Math.round(
              performance.now() - requestStartedAt,
            );
            setStatus(
              `First token received in ${firstTokenLatencyRef.current} ms`,
            );
          }
          setMessages((current) => current.map((message) =>
            message.id === assistantId
              ? { ...message, content: token }
              : message,
          ));
        },
        onSources: (sources) => {
          if (!mountedRef.current || activeRequestRef.current !== requestId) {
            return;
          }
          setMessages((current) => current.map((message) =>
            message.id === assistantId
              ? { ...message, sources }
              : message,
          ));
        },
        onTrace: (decision) => {
          if (!mountedRef.current || activeRequestRef.current !== requestId) {
            return;
          }
          setMessages((current) => current.map((message) =>
            message.id === assistantId
              ? {
                  ...message,
                  trace: [...(message.trace ?? []), decision],
                }
              : message,
          ));
        },
        onGraph: (event) => {
          if (!mountedRef.current || activeRequestRef.current !== requestId) {
            return;
          }
          setMessages((current) => current.map((message) =>
            message.id === assistantId
              ? {
                  ...message,
                  graphEvents: [
                    ...(message.graphEvents ?? []),
                    event,
                  ],
                }
              : message,
          ));
        },
        onApproval: (request) => {
          if (!mountedRef.current || activeRequestRef.current !== requestId) {
            return;
          }
          setMessages((current) => current.map((message) =>
            message.id === assistantId
              ? { ...message, approvalRequest: request }
              : message,
          ));
        },
      });
      if (
        !mountedRef.current ||
        activeRequestRef.current !== requestId
      ) {
        return;
      }
      setStatus(
        firstTokenLatencyRef.current === null
          ? "Response complete"
          : `Response complete · first token ${firstTokenLatencyRef.current} ms`,
      );
    } catch (caughtError) {
      if (
        !mountedRef.current ||
        activeRequestRef.current !== requestId
      ) {
        return;
      }
      if (controller.signal.aborted) {
        return;
      }
      setMessages((current) => current.filter((message) =>
        message.id !== assistantId || message.content.length > 0,
      ));
      const prefix = caughtError instanceof ApiError
        ? caughtError.kind === "client"
          ? "Request error"
          : caughtError.kind === "server"
            ? "Service error"
            : "Network error"
        : "Request error";
      setError(`${prefix}: ${caughtError instanceof Error ? caughtError.message : "Unable to get a response."}`);
      setStatus(
        firstTokenLatencyRef.current === null
          ? "Response failed before first token"
          : `Response failed · first token ${firstTokenLatencyRef.current} ms`,
      );
      void queryClient.invalidateQueries({ queryKey: ["health"] });
    } finally {
      if (
        mountedRef.current &&
        activeRequestRef.current === requestId
      ) {
        controllerRef.current = null;
      }
    }
  }, [isPending, mutateAsync, queryClient, token]);

  const sendMessage = useCallback((text: string) => startMessage(text), [startMessage]);

  const stopMessage = useCallback(() => {
    controllerRef.current?.abort();
    controllerRef.current = null;
    setMessages((current) => current.filter((message) =>
      message.role !== "assistant" || message.content.length > 0,
    ));
    setError(null);
    setStatus(
      firstTokenLatencyRef.current === null
        ? "Generation stopped before first token"
        : `Generation stopped · first token ${firstTokenLatencyRef.current} ms`,
    );
  }, []);

  const retryMessage = useCallback(() => {
    if (lastPromptRef.current) {
      void startMessage(lastPromptRef.current, true);
    }
  }, [startMessage]);

  const respondToApproval = useCallback((approved: boolean) => {
    if (lastPromptRef.current) {
      setMessages((current) => current.map((message) =>
        message.approvalRequest
          ? { ...message, approvalRequest: undefined }
          : message,
      ));
      void startMessage(lastPromptRef.current, true, approved);
    }
  }, [startMessage]);

  const clearMessages = useCallback(async () => {
    activeRequestRef.current += 1;
    controllerRef.current?.abort();
    controllerRef.current = null;
    resetMutation();
    lastPromptRef.current = null;
    firstTokenLatencyRef.current = null;
    setMessages([
      createMessage(
        "assistant",
        "Hello! I am Atlas Copilot. How can I help you today?",
      ),
    ]);
    setError(null);
    setStatus("Ready");
    if (token) {
      try {
        await clearChatMemory(conversationIdRef.current, token);
      } catch (caughtError) {
        setError(
          caughtError instanceof Error
            ? caughtError.message
            : "Could not clear Atlas conversation memory.",
        );
      }
    }
  }, [resetMutation, token]);

  return {
    messages,
    isTyping,
    error,
    status,
    sendMessage,
    stopMessage,
    retryMessage,
    respondToApproval,
    clearMessages,
  };
}
