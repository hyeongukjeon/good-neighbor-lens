import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  optimizeDeps: { exclude: ["maplibre-gl"] },
  build: {
    rollupOptions: {
      input: { main: "index.html", compare: "compare.html", cover: "cover.html", slides: "slides.html" },
    },
  },
});
