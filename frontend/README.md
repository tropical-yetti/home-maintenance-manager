# frontend

Vue 3 (Composition API, `<script setup>`) + Vite. See the root `README.md`
for install/run instructions, Docker, and LAN-access notes — this file only
covers things specific to the Vue implementation.

## Structure

- `src/api/client.js` — fetch wrapper; defaults the API base to the page's
  own hostname on port 8000 (see the root README's "Accessing from other
  devices" section)
- `src/composables/useForecast.js` — shared reactive forecast state
  (module-scope `ref`, so every importer gets the same instance), used by
  both `App.vue` (nav badge) and `ForecastPage.vue` (the table)
- `src/pages/*.vue` — one per route
- `src/style.css` — plain CSS, no build-step coupling

## Not yet done

- No automated tests for the frontend (the backend has a pytest suite;
  consider adding component/e2e tests here too)
