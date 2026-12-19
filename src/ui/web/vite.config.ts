import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.dirname(fileURLToPath(import.meta.url));

// Backend targeted by the /api proxy. The default keeps the local flow (npm run
// dev outside the container); the dev container injects VITE_BACKEND_URL.
const backend = process.env.VITE_BACKEND_URL ?? "http://127.0.0.1:7860";

// Build output goes to src/ui/dist so the Python server serves the compiled
// SPA; the AppImage packages ui/ as server.py + tools.json + dist only.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: path.resolve(root, "../dist"),
    emptyOutDir: true,
    chunkSizeWarningLimit: 600,
    rollupOptions: {
      output: {
        manualChunks: {
          three: ["three"],
        },
      },
    },
  },
  server: {
    port: 7860,
    proxy: {
      "/api": backend,
      "/tools.json": backend,
      "/tools.pt-BR.json": backend,
      "/animation-catalog": backend,
    },
  },
});
