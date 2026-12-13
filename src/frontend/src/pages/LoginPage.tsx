import { useState } from "react";
import type { FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthProvider";
import { Button } from "../components/ui/Button";

interface LoginLocationState {
  from?: {
    pathname?: string;
  };
}

export default function LoginPage() {
  const { signIn, sessionNotice } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [token, setToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const from = (location.state as LoginLocationState | null)?.from?.pathname;
  const destination =
    from?.startsWith("/") && !from.startsWith("//") ? from : "/";

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const candidate = token.trim();
    if (!candidate || isSubmitting) {
      return;
    }

    setError(null);
    setIsSubmitting(true);
    try {
      await signIn(candidate);
      navigate(destination, { replace: true });
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Unable to verify the bearer token.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="mx-auto flex min-h-screen max-w-lg items-center px-6 py-12">
      <section className="w-full rounded-xl border border-gray-200 bg-white p-8 shadow-sm">
        <p className="text-sm font-semibold uppercase tracking-wide text-blue-700">
          Atlas Copilot
        </p>
        <h1 className="mt-2 text-2xl font-bold text-gray-900">Sign in</h1>
        <p className="mt-2 text-gray-700">
          Enter your workspace bearer token to continue.
        </p>
        {sessionNotice && (
          <p className="mt-4 text-sm text-amber-800" role="status">
            {sessionNotice}
          </p>
        )}
        {error && (
          <p className="mt-4 text-sm text-red-700" role="alert">
            {error}
          </p>
        )}
        <form className="mt-6 space-y-4" onSubmit={handleSubmit}>
          <div>
            <label
              className="mb-1 block text-sm font-medium text-gray-900"
              htmlFor="bearer-token"
            >
              Bearer token
            </label>
            <input
              autoComplete="current-password"
              className="w-full rounded-lg border border-gray-400 px-3 py-2 focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700"
              id="bearer-token"
              onChange={(event) => setToken(event.target.value)}
              required
              spellCheck={false}
              type="password"
              value={token}
            />
          </div>
          <Button type="submit" disabled={!token.trim() || isSubmitting}>
            {isSubmitting ? "Verifying…" : "Continue"}
          </Button>
        </form>
      </section>
    </main>
  );
}
