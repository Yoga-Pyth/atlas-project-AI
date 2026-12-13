export function TypingIndicator() {
  return (
    <div
      className="mb-4 inline-flex items-center gap-1 rounded-2xl bg-gray-100 px-4 py-3"
      role="status"
      aria-label="Atlas is typing"
    >
      <span className="h-2 w-2 animate-bounce rounded-full bg-gray-500" />
      <span className="h-2 w-2 animate-bounce rounded-full bg-gray-500 [animation-delay:150ms]" />
      <span className="h-2 w-2 animate-bounce rounded-full bg-gray-500 [animation-delay:300ms]" />
    </div>
  );
}

