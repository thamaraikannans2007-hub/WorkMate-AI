import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    proxy: {
      // Matches the documented backend port (uvicorn --port 8002) and the
      // default VITE_API_BASE_URL in .env.example.
      "/api": "http://127.0.0.1:8002",
      "/health": "http://127.0.0.1:8002",
    },
  },
});
