
import type { ReactNode } from "react";

interface AppLayoutProps {
  children: ReactNode;
}

export function AppLayout({ children }: AppLayoutProps) {
  return (
    <div className="atlas-layout">
      <aside className="atlas-sidebar">
        <div>
          <p className="atlas-brand-mark">AC</p>
          <h1 className="atlas-brand">Atlas Copilot</h1>
        </div>

        <nav className="atlas-navigation" aria-label="Primary navigation">
          <a href="/" className="atlas-nav-link atlas-nav-link-active">Dashboard</a>
          <a href="#tickets" className="atlas-nav-link">Tickets</a>
          <a href="#documents" className="atlas-nav-link">Documents</a>
          <a href="#assistant" className="atlas-nav-link">AI Assistant</a>
        </nav>

        <p className="atlas-sidebar-status">Workspace online</p>
      </aside>

      <main className="atlas-main">
        <header className="atlas-header">
          <div>
            <p className="atlas-eyebrow">Support operations</p>
            <h2>Atlas Copilot Workspace</h2>
          </div>
          <span className="atlas-header-status">Day 6 Project</span>
        </header>

        <div className="atlas-content">{children}</div>
      </main>
    </div>
  );
}
