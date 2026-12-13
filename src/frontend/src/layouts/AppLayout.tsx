
import { NavLink, Outlet } from "react-router-dom";

import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";

const navigation = [
  { to: "/", label: "Dashboard", end: true },
  { to: "/tickets", label: "Tickets" },
  { to: "/documents", label: "Documents" },
  { to: "/assistant", label: "AI Assistant" },
];

export function AppLayout() {
  const { signOut } = useAuth();

  return (
    <div className="atlas-layout">
      <a
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:bg-white focus:p-3"
        href="#main-content"
      >
        Skip to main content
      </a>
      <aside className="atlas-sidebar">
        <div>
          <p className="atlas-brand-mark">AC</p>
          <h1 className="atlas-brand">Atlas Copilot</h1>
        </div>

        <nav className="atlas-navigation" aria-label="Primary navigation">
          {navigation.map(({ to, label, end }) => (
            <NavLink
              className={({ isActive }) =>
                `atlas-nav-link${isActive ? " atlas-nav-link-active" : ""}`
              }
              end={end}
              key={to}
              to={to}
            >
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="atlas-sidebar-footer">
          <p className="atlas-sidebar-status" role="status">Workspace online</p>
          <Button variant="outline" onClick={signOut}>Sign out</Button>
        </div>
      </aside>

      <main className="atlas-main">
        <header className="atlas-header">
          <div>
            <p className="atlas-eyebrow">Support operations</p>
            <h1>Atlas Copilot Workspace</h1>
          </div>
          <span className="atlas-header-status">Full-stack v1</span>
        </header>

        <div className="atlas-content" id="main-content">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
