
import type { ReactNode } from "react";

interface AppLayoutProps {
  children: ReactNode;
}

export function AppLayout({ children }: AppLayoutProps) {
  return (
    <div className="flex min-h-screen bg-gray-50">
      {/* Sidebar */}
      <aside className="hidden w-64 flex-col bg-slate-900 p-6 text-white md:flex">
        <h1 className="mb-10 text-2xl font-bold">
          Atlas Copilot
        </h1>

        <nav className="flex flex-col gap-4">
          <a href="/" className="rounded-lg bg-slate-700 px-4 py-3">
            Dashboard
          </a>

          <a href="#tickets" className="rounded-lg px-4 py-3 hover:bg-slate-700">
            Tickets
          </a>

          <a href="#documents" className="rounded-lg px-4 py-3 hover:bg-slate-700">
            Documents
          </a>

          <a href="#assistant" className="rounded-lg px-4 py-3 hover:bg-slate-700">
            AI Assistant
          </a>
        </nav>
      </aside>

      {/* Main Content */}
      <main className="min-w-0 flex-1">
        <header className="flex items-center justify-between border-b bg-white px-6 py-5">
          <h2 className="text-xl font-semibold text-gray-800">
            Atlas Copilot Workspace
          </h2>

          <span className="text-sm text-gray-500">
            Day 6 Project
          </span>
        </header>

        <div className="p-6">
          {children}
        </div>
      </main>
    </div>
  );
}
