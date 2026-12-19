
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const apiTarget = env.ATLAS_API_PROXY_TARGET ?? "http://127.0.0.1:8001";

  return {
    envDir: "../..",
    plugins: [
      react(),
      tailwindcss(),
    ],

    server: {
      port: 5173,
      host: "localhost",
      proxy: {
        "/api": {
          target: apiTarget,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api/, ""),
        },
      },
    },

    test: {
      globals: true,
      environment: "jsdom",
      setupFiles: "./src/test/setup.ts",
      css: true,
      coverage: {
        provider: "v8",
        reporter: ["text", "html"],
        include: [
          "src/App.tsx",
          "src/auth/**/*.tsx",
          "src/components/chat/**/*.tsx",
          "src/hooks/useChat.ts",
          "src/layouts/AppLayout.tsx",
          "src/pages/LoginPage.tsx",
          "src/services/authService.ts",
          "src/services/chatService.ts",
        ],
        thresholds: {
          lines: 80,
          functions: 80,
          branches: 70,
          statements: 80,
        },
      },
    },
  };
});
