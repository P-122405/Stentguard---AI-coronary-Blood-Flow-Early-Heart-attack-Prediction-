import react from "@vitejs/plugin-react";
// `defineConfig` from "vitest/config" (a superset of vite's own) so the
// `test` block below type-checks -- no dev-server proxy is used: the
// frontend calls the FastAPI backend directly via VITE_API_BASE_URL,
// relying on Phase 6 Step 1's CORS middleware (STENTGUARD_CORS_ORIGINS)
// rather than a same-origin proxy.
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    restoreMocks: true,
  },
});
