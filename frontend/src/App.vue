<script setup>
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useForecast } from "./composables/useForecast.js";

const FORECAST_POLL_MS = 5 * 60 * 1000;

const navItems = [
  { to: "/", label: "Forecast" },
  { to: "/assets", label: "Assets" },
  { to: "/maintenance-plans", label: "Maintenance Plans" },
  { to: "/supplies", label: "Supplies" },
  { to: "/work-orders", label: "Work Orders" },
  { to: "/locations", label: "Locations" },
  { to: "/service-providers", label: "Service Providers" },
  { to: "/budget", label: "Budget" },
  { to: "/annual-review", label: "Annual Review" },
];

const { forecast, loadForecast } = useForecast();

const upcomingCount = computed(
  () => forecast.value.filter((f) => f.status === "overdue" || f.status === "due_soon").length
);

// Drawer only applies at tablet widths (768-1024px, see style.css) — CSS hides the
// toggle button itself outside that range, so there's no mobile/desktop state to track.
const drawerOpen = ref(false);

function closeDrawer() {
  drawerOpen.value = false;
}

let pollInterval;
onMounted(() => {
  loadForecast();
  pollInterval = setInterval(loadForecast, FORECAST_POLL_MS);
});
onUnmounted(() => clearInterval(pollInterval));
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <button
        type="button"
        class="drawer-toggle"
        aria-label="Toggle navigation"
        @click="drawerOpen = !drawerOpen"
      >
        ☰
      </button>
      <h1>Home Maintenance Manager</h1>
      <nav class="top-nav">
        <router-link
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="nav-link"
          active-class="active"
        >
          {{ item.label }}
          <span v-if="item.to === '/' && upcomingCount > 0" class="nav-badge">{{
            upcomingCount
          }}</span>
        </router-link>
      </nav>
    </header>

    <div v-if="drawerOpen" class="drawer-overlay" @click="closeDrawer" />
    <nav class="drawer" :class="{ open: drawerOpen }">
      <router-link
        v-for="item in navItems"
        :key="item.to"
        :to="item.to"
        class="nav-link"
        active-class="active"
        @click="closeDrawer"
      >
        {{ item.label }}
        <span v-if="item.to === '/' && upcomingCount > 0" class="nav-badge">{{
          upcomingCount
        }}</span>
      </router-link>
    </nav>

    <main class="app-main">
      <router-view />
    </main>

    <nav class="bottom-nav">
      <router-link
        v-for="item in navItems"
        :key="item.to"
        :to="item.to"
        class="nav-link"
        active-class="active"
      >
        {{ item.label }}
        <span v-if="item.to === '/' && upcomingCount > 0" class="nav-badge">{{
          upcomingCount
        }}</span>
      </router-link>
    </nav>
  </div>
</template>
