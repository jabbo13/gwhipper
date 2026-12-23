import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // The security policy only allows separate files, not ones embedded in others.
  // The licenses of what the page includes, such as React's, must come with it.
  build: { assetsInlineLimit: 0, license: { fileName: "licenses/page.md" } },
  server: { proxy: { "/api": "http://localhost:8080" } },
});
