import { useCallback, useEffect, useRef, useState } from "react";

import { sendChatMessage } from "../services/chatService";
import type { ChatMessage } from "../types/chat";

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

export function useChat() {
  const [messages, setMessages] = useState<ChatMessage[]>([
    createMessage(
      "assistant",
      "Hello! I am Atlas Copilot. How can I help you today?",
    ),
  ]);
  const [isTyping, setIsTyping] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const mountedRef = useRef(true);
  const activeRequestRef = useRef(0);
  const sendingRef = useRef(false);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      activeRequestRef.current += 1;
    };
  }, []);

  const sendMessage = useCallback(async (text: string) => {
    const trimmedText = text.trim();
    if (!trimmedText) {
      return;
    }
    if (trimmedText.length < 10 || trimmedText.length > 20000) {
      setError("Message must be between 10 and 20,000 characters.");
      return;
    }
    if (sendingRef.current) {
      return;
    }

    sendingRef.current = true;
    const optimisticId = `user-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    const requestId = ++activeRequestRef.current;
    setError(null);
    setMessages((current) => [
      ...current,
      createMessage("user", trimmedText, optimisticId),
    ]);
    setIsTyping(true);

    try {
      const reply = await sendChatMessage(trimmedText);
      if (
        !mountedRef.current ||
        activeRequestRef.current !== requestId
      ) {
        return;
      }
      setMessages((current) => [
        ...current,
        createMessage("assistant", reply.content),
      ]);
    } catch (caughtError) {
      if (
        !mountedRef.current ||
        activeRequestRef.current !== requestId
      ) {
        return;
      }
      setMessages((current) =>
        current.filter((message) => message.id !== optimisticId),
      );
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Unable to get a response.",
      );
    } finally {
      if (
        mountedRef.current &&
        activeRequestRef.current === requestId
      ) {
        sendingRef.current = false;
        setIsTyping(false);
      }
    }
  }, []);

  const clearMessages = useCallback(() => {
    activeRequestRef.current += 1;
    sendingRef.current = false;
    setIsTyping(false);
    setMessages([
      createMessage(
        "assistant",
        "Hello! I am Atlas Copilot. How can I help you today?",
      ),
    ]);
    setError(null);
  }, []);

  return {
    messages,
    isTyping,
    error,
    sendMessage,
    clearMessages,
  };
}
