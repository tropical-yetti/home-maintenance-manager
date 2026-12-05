import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vite";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    vue(),
    VitePWA({
      // Silent self-update: this app has no "new version available" prompt UI, and a
      // household maintenance tracker doesn't need one — just pick up the latest
      // build on next load, same as a normal (non-PWA) page refresh would.
      registerType: "autoUpdate",
      manifest: {
        name: "Home Maintenance Manager",
        short_name: "HMM",
        description: "Track assets, maintenance plans, work orders, and the household budget they drive.",
        theme_color: "#33450d",
        background_color: "#fafaf5",
        display: "standalone",
        start_url: "/",
        icons: [
          { src: "icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png" },
          { src: "icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ],
      },
      workbox: {
        // Precaches only the built JS/CSS/HTML/icons (PLAN.md §6's "cache de assets
        // estáticos") — no runtimeCaching entries for /api/*, which lives on a
        // different origin/port anyway. Budget, forecast, and work-order data must
        // always hit the network when it's available; silently serving yesterday's
        // cached numbers for a financial/maintenance app would be worse than no
        // offline support at all. Offline means the app shell still loads; it
        // doesn't mean stale data pretends to be current.
        globPatterns: ["**/*.{js,css,html,svg,png,ico}"],
      },
    }),
  ],
  server: {
    port: 5173,
    host: true,
  },
  preview: {
    port: 5173,
    host: true,
  },
  test: {
    environment: "jsdom",
    globals: true,
  },
});
