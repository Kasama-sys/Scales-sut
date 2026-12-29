import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Backend (python run.py) runs on port 8000.
// `npm run dev`  -> http://localhost:5173 with hot reload, API + WebSocket proxied to the backend
// `npm run build` -> dist/  (FastAPI serves it at http://localhost:8000)
const BACKEND = "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: {
      "/api": BACKEND,
      "/ws": { target: BACKEND, ws: true },
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});
