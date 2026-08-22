import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// StentGuard frontend -- Phase 1 scaffold only.
// A dev-server proxy to the FastAPI backend is added starting Phase 9
// (docs/STENTGUARD_ARCHITECTURE_DRAFT.md, Section 27).
export default defineConfig({
  plugins: [react()],
});
