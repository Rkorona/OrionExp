import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Relative base: KernelSU serves webroot/ from its own origin.
export default defineConfig({
  base: "./",
  plugins: [react()],
  build: { outDir: "../core/module/webroot", emptyOutDir: true },
});
