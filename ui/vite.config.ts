/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// "npm run dev" serves the screens on :5173 and passes /api to the Python server on :8770.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": { target: "http://127.0.0.1:8770" } } },
  test: { environment: "jsdom", globals: true, include: ["tests/**/*.test.tsx"] },
});
