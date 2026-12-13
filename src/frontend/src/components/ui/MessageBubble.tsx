
interface MessageBubbleProps {
  message: string;
  sender: "user" | "assistant";
  timestamp?: string;
}

export function MessageBubble({
  message,
  sender,
  timestamp,
}: MessageBubbleProps) {
  const isUser = sender === "user";

  return (
    <div
      className={`mb-4 flex ${
        isUser ? "justify-end" : "justify-start"
      }`}
    >
      <div
        className={`max-w-[80%] rounded-2xl px-4 py-3 ${
          isUser
            ? "bg-blue-600 text-white"
            : "bg-gray-100 text-gray-900"
        }`}
      >
        <p className="whitespace-pre-wrap text-sm">{message}</p>

        {timestamp && (
          <span className="mt-2 block text-xs opacity-70">
            {timestamp}
          </span>
        )}
      </div>
    </div>
  );
}
