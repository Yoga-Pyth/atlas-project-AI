import { useState } from "react";
import type { FormEvent } from "react";

import { Button } from "../ui/Button";

interface ChatInputProps {
  onSend: (message: string) => Promise<void>;
  onStop: () => void;
  isTyping: boolean;
}

export function ChatInput({ onSend, onStop, isTyping }: ChatInputProps) {
  const [value, setValue] = useState("");
  const trimmedValue = value.trim();
  const validationMessage =
    trimmedValue.length > 0 && trimmedValue.length < 10
      ? "Enter at least 10 non-whitespace characters."
      : null;

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!trimmedValue || isTyping) {
      return;
    }
    setValue("");
    await onSend(trimmedValue);
  };

  return (
    <form onSubmit={handleSubmit} className="mt-4 space-y-2">
      <label htmlFor="chat-message" className="sr-only">
        Chat message
      </label>
      <div className="flex gap-3">
        <input
          id="chat-message"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          aria-invalid={Boolean(validationMessage)}
          aria-describedby={
            validationMessage ? "chat-message-validation" : undefined
          }
          placeholder="Ask Atlas about a ticket or document..."
          maxLength={20000}
          disabled={isTyping}
          className="min-w-0 flex-1 rounded-lg border border-gray-300 px-3 py-2 focus:border-blue-500 focus:outline-none"
        />
        {isTyping ? (
          <Button type="button" variant="danger" onClick={onStop}>
            Stop
          </Button>
        ) : (
          <Button type="submit" disabled={trimmedValue.length < 10}>
            Send
          </Button>
        )}
      </div>
      {validationMessage && (
        <p
          id="chat-message-validation"
          className="text-sm text-red-700"
          role="alert"
        >
          {validationMessage}
        </p>
      )}
    </form>
  );
}
