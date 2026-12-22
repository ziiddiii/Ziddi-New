import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import tsconfigPaths from "vite-tsconfig-paths";
import { tanstackRouter } from "@tanstack/router-plugin/vite";

// Static single-page app: built to dist/ and served as plain files.
export default defineConfig({
  plugins: [tanstackRouter({ target: "react", autoCodeSplitting: true }), react(), tailwindcss(), tsconfigPaths()],
  envPrefix: ["VITE_", "REACT_APP_"],
  resolve: { dedupe: ["react", "react-dom", "@tanstack/react-router"] },
  build: { outDir: "dist" },
  preview: { host: "0.0.0.0", port: 3000, strictPort: true, allowedHosts: true },
  server: {
    host: "0.0.0.0",
    port: 3000,
    strictPort: true,
    allowedHosts: true,
    hmr: { clientPort: 443, protocol: "wss" },
  },
});
