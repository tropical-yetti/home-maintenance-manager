<script setup>
import { computed, onMounted, onUnmounted } from "vue";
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
];

const { forecast, loadForecast } = useForecast();

const upcomingCount = computed(
  () => forecast.value.filter((f) => f.status === "overdue" || f.status === "due_soon").length
);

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
      <h1>Home Maintenance Manager</h1>
      <nav>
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
    <main class="app-main">
      <router-view />
    </main>
  </div>
</template>
