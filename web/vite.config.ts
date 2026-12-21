import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The development server proxies the local REST API to `hsf serve` on its
// default loopback address. In production the built files are served by the
// FastAPI application itself, so the browser is same-origin with the API.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8722",
        changeOrigin: true,
        configure: (proxy) => {
          proxy.on("proxyReq", (proxyReq) => {
            // The browser sends the dev-server origin; the REST guard permits
            // only the service's own origin. Drop it so the proxied request is
            // treated as a local same-origin call.
            proxyReq.removeHeader("origin");
          });
        },
      },
    },
  },
});
