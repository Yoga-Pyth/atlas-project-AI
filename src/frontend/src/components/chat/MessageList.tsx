import { MessageBubble } from "../ui/MessageBubble";
import type { ChatMessage } from "../../types/chat";
import { TypingIndicator } from "./TypingIndicator";

interface MessageListProps {
  messages: ChatMessage[];
  isTyping: boolean;
}

export function MessageList({ messages, isTyping }: MessageListProps) {
  return (
    <div
      className="max-h-[420px] min-h-[220px] overflow-y-auto rounded-lg bg-white p-4"
      role="log"
      aria-live="polite"
      aria-atomic="false"
      aria-relevant="additions text"
    >
      {messages.map((message) => (
        <MessageBubble
          key={message.id}
          sender={message.role}
          message={message.content}
          timestamp={message.timestamp}
          sources={message.sources}
          trace={message.trace}
          graphEvents={message.graphEvents}
        />
      ))}
      {isTyping && <TypingIndicator />}
    </div>
  );
}
