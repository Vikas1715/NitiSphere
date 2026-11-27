/// <reference types="vitest" />
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv, type Plugin } from "vite";

/** Adds <link rel="preconnect"> for the API and Supabase so the TLS handshake starts while the JS is still downloading. */
function preconnect(env: Record<string, string>): Plugin {
  const origins = [env.VITE_API_URL, env.VITE_SUPABASE_URL].filter(Boolean).map((u) => { try { return new URL(u).origin; } catch { return ""; } }).filter(Boolean);
  return {
    name: "nitisphere-preconnect",
    transformIndexHtml: () => origins.map((href) => ({ tag: "link", attrs: { rel: "preconnect", href, crossorigin: "" }, injectTo: "head" as const })),
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");
  return {
    plugins: [react(), preconnect(env)],
    server: { port: 5173 },
    build: {
      target: "es2020",
      sourcemap: false,
      rollupOptions: {
        output: {
          // Stable vendor chunks are cached by the browser across deployments of the app code.
          manualChunks: {
            react: ["react", "react-dom", "react-router-dom"],
            icons: ["lucide-react"],
          },
        },
      },
    },
    test: { environment: "jsdom", globals: true, setupFiles: ["./src/test-setup.ts"], css: false },
  };
});
