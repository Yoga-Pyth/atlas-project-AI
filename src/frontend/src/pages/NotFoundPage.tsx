import { Link } from "react-router-dom";

export default function NotFoundPage() {
  return (
    <main className="mx-auto max-w-2xl px-6 py-16">
      <h1 className="text-2xl font-bold text-gray-900">Page not found</h1>
      <p className="mt-2 text-gray-700">The requested Atlas Copilot page does not exist.</p>
      <Link className="mt-4 inline-block text-blue-800 underline" to="/">
        Return to dashboard
      </Link>
    </main>
  );
}
