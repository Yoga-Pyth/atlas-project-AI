import { useQuery } from "@tanstack/react-query";

import { Button } from "../ui/Button";
import { Card } from "../ui/Card";
import { ChatInput } from "./ChatInput";
import { MessageList } from "./MessageList";
import { useChat } from "../../hooks/useChat";
import { getHealth } from "../../services/api";

export function ChatPanel() {
  const {
    messages,
    isTyping,
    error,
    status,
    sendMessage,
    stopMessage,
    retryMessage,
    clearMessages,
    respondToApproval,
  } = useChat();
  const health = useQuery({
    queryKey: ["health"],
    queryFn: getHealth,
  });

  return (
    <section id="assistant-panel">
      <Card
        title={
          <div className="flex items-center justify-between">
            <span>AI Assistant</span>
            <Button variant="outline" onClick={clearMessages}>
              Clear
            </Button>
          </div>
        }
      >
        <MessageList
          messages={messages}
          isTyping={isTyping}
          onApprove={() => respondToApproval(true)}
          onDeny={() => respondToApproval(false)}
        />
        <p className="mt-2 text-sm text-gray-500" role="status" aria-live="polite">
          {isTyping ? status : health.isPending ? "Checking Atlas connection" : health.isError ? "Atlas API unavailable" : status}
        </p>
        {error && (
          <div className="mt-3 flex items-center justify-between gap-3 rounded-lg bg-red-50 p-3 text-sm text-red-700" role="alert">
            {error}
            <Button variant="outline" onClick={retryMessage}>Retry</Button>
          </div>
        )}
        <ChatInput onSend={sendMessage} onStop={stopMessage} isTyping={isTyping} />
      </Card>
    </section>
  );
}
