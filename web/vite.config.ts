import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// el build va dentro del paquete Python, que lo sirve con FastAPI
export default defineConfig({
  plugins: [react()],
  build: { outDir: "../src/tripes/web/dist", emptyOutDir: true },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
