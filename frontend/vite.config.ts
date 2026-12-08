import { fileURLToPath, URL } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    // Application installable et hors-ligne (lot 26.2, E81). Le service worker ne met en cache que
    // l'application ; les données du terrain vivent dans IndexedDB, jamais dans ce cache.
    VitePWA({
      registerType: "prompt",
      injectRegister: false,
      includeAssets: ["icons/apple-touch-icon.png"],
      manifest: {
        name: "GMAO Project",
        short_name: "GMAO",
        description: "Maintenance : OT du jour, interventions et demandes, même hors-ligne.",
        lang: "fr",
        start_url: "/terrain",
        scope: "/",
        display: "standalone",
        orientation: "portrait",
        theme_color: "#0f172a",
        background_color: "#ffffff",
        icons: [
          { src: "/icons/pwa-192.png", sizes: "192x192", type: "image/png" },
          { src: "/icons/pwa-512.png", sizes: "512x512", type: "image/png" },
          {
            src: "/icons/maskable-512.png",
            sizes: "512x512",
            type: "image/png",
            purpose: "maskable",
          },
        ],
      },
      workbox: {
        globPatterns: ["**/*.{js,css,html,svg,png,woff2}"],
        maximumFileSizeToCacheInBytes: 8 * 1024 * 1024,
        navigateFallback: "/index.html",
        navigateFallbackDenylist: [/^\/api\//, /^\/admin\//, /^\/static\//, /^\/media\//],
        cleanupOutdatedCaches: true,
      },
      devOptions: { enabled: false },
    }),
  ],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  server: {
    host: true,
    port: 5173,
    watch: process.env.VITE_USE_POLLING ? { usePolling: true, interval: 300 } : undefined,
    proxy: {
      "/api/": { target: process.env.VITE_API_PROXY ?? "http://localhost:8000" },
      "/admin/": { target: process.env.VITE_API_PROXY ?? "http://localhost:8000" },
      "/static/": { target: process.env.VITE_API_PROXY ?? "http://localhost:8000" },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
    // Les parcours complets (saisie, dialogue, requêtes simulées) dépassent 5 s quand la
    // machine est chargée : marge pour éviter les échecs dus au seul temps d'exécution.
    testTimeout: 15_000,
    // Un worker par cœur sature la machine (jsdom) : des tests ratent leurs délais au hasard.
    // La moitié des cœurs garde la suite stable, sans l'allonger sensiblement.
    maxWorkers: "50%",
  },
});
