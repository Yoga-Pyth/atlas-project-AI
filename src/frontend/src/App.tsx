import { lazy, Suspense } from "react";
import type { ReactNode } from "react";
import {
  BrowserRouter,
  Navigate,
  Outlet,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";

import { useAuth } from "./auth/AuthProvider";
import { AppLayout } from "./layouts/AppLayout";
import LoginPage from "./pages/LoginPage";
import NotFoundPage from "./pages/NotFoundPage";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const TicketsPage = lazy(() => import("./pages/TicketsPage"));
const DocumentsPage = lazy(() => import("./pages/DocumentsPage"));
const AssistantPage = lazy(() => import("./pages/AssistantPage"));

function ProtectedRoute() {
  const { isReady, token } = useAuth();
  const location = useLocation();

  if (!isReady) {
    return (
      <main className="p-8" role="status">
        Verifying your Atlas session…
      </main>
    );
  }
  if (!token) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }
  return <Outlet />;
}

function LazyPage({ children }: { children: ReactNode }) {
  return (
    <Suspense
      fallback={
        <p className="p-6 text-gray-700" role="status">
          Loading page…
        </p>
      }
    >
      {children}
    </Suspense>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />}>
          <Route index element={<LazyPage><Dashboard /></LazyPage>} />
          <Route path="tickets" element={<LazyPage><TicketsPage /></LazyPage>} />
          <Route
            path="documents"
            element={<LazyPage><DocumentsPage /></LazyPage>}
          />
          <Route
            path="assistant"
            element={<LazyPage><AssistantPage /></LazyPage>}
          />
        </Route>
      </Route>
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
}
