
import type { SourceCitation } from "../../types/chat";

interface MessageBubbleProps {
  message: string;
  sender: "user" | "assistant";
  timestamp?: string;
  sources?: SourceCitation[];
}

function sourceHref(source: SourceCitation): string {
  return source.url ??
    `/documents?source=${encodeURIComponent(source.source)}`;
}

function renderAnswer(message: string, sources: SourceCitation[]) {
  return message.split(/(\[\d+\])/g).map((part, index) => {
    const match = /^\[(\d+)\]$/.exec(part);
    if (!match) {
      return part;
    }
    const source = sources.find(
      (item) => item.number === Number(match[1]),
    );
    if (!source) {
      return part;
    }
    return (
      <a
        key={`${part}-${index}`}
        href={sourceHref(source)}
        className="font-semibold underline"
        aria-label={`Source ${source.number}: ${source.title}`}
      >
        {part}
      </a>
    );
  });
}

export function MessageBubble({
  message,
  sender,
  timestamp,
  sources = [],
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
        <p className="whitespace-pre-wrap text-sm">
          {renderAnswer(message, sources)}
        </p>

        {sources.length > 0 && (
          <div className="mt-3 border-t border-gray-300 pt-2 text-xs">
            <strong>Sources</strong>
            <ul className="mt-1 space-y-1">
              {sources.map((source) => (
                <li key={`${source.id}-${source.chunk_index}`}>
                  <a
                    href={sourceHref(source)}
                    className="underline"
                  >
                    [{source.number}] {source.title}
                  </a>
                </li>
              ))}
            </ul>
          </div>
        )}

        {timestamp && (
          <span className="mt-2 block text-xs opacity-70">
            {timestamp}
          </span>
        )}
      </div>
    </div>
  );
}
