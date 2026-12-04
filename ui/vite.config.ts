import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// While developing, the page is served by Vite and the calculation API runs separately on port 8000
// (uv run uvicorn api.main:app). Requests to /calculate are passed on to it.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/calculate": "http://127.0.0.1:8000" },
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test-setup.ts",
  },
});
