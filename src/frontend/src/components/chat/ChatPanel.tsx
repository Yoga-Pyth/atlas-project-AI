import { Button } from "../ui/Button";
import { Card } from "../ui/Card";
import { ChatInput } from "./ChatInput";
import { MessageList } from "./MessageList";
import { useChat } from "../../hooks/useChat";

export function ChatPanel() {
  const { messages, isTyping, error, sendMessage, clearMessages } = useChat();

  return (
    <section id="assistant">
      <Card
        title={
          <div className="flex items-center justify-between">
            <span>AI Assistant</span>
            <Button variant="outline" onClick={clearMessages} disabled={isTyping}>
              Clear
            </Button>
          </div>
        }
      >
        <MessageList messages={messages} isTyping={isTyping} />
        {error && (
          <p className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-700" role="alert">
            {error}
          </p>
        )}
        <ChatInput onSend={sendMessage} isTyping={isTyping} />
      </Card>
    </section>
  );
}
