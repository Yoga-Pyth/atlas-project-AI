import { ChatPanel } from "../components/chat/ChatPanel";

export default function AssistantPage() {
  return (
    <section aria-labelledby="assistant-heading" className="space-y-6">
      <div>
        <p className="atlas-eyebrow">AI-powered support</p>
        <h2
          className="mt-1 text-2xl font-bold text-gray-900"
          id="assistant-heading"
        >
          AI Assistant
        </h2>
      </div>
      <ChatPanel />
    </section>
  );
}
