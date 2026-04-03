import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  // 默认 8010，避免与占用 8000 的其他项目冲突；可在 frontend/.env 里设 VITE_API_PROXY
  const apiTarget = env.VITE_API_PROXY || "http://127.0.0.1:8010";

  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: {
        "/api": {
          target: apiTarget,
          changeOrigin: true,
        },
      },
    },
  };
});
