<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { api } from "../api/client.js";
import { useForecast } from "../composables/useForecast.js";

const STATUS_LABELS = {
  overdue: "Overdue",
  due_soon: "Due soon",
  ok: "OK",
  unscheduled: "Unscheduled",
};

// Mapped from the real `status` field — unlike the DS mockup's hand-picked icons per
// specific appliance, the forecast endpoint has no asset-category field to key off.
const STATUS_ICONS = {
  overdue: "warning",
  due_soon: "schedule",
  ok: "check_circle",
  unscheduled: "event_busy",
};

const STATUS_FILTER_OPTIONS = [
  { key: "overdue", label: "Overdue" },
  { key: "due_soon", label: "Due soon" },
  { key: "ok", label: "OK" },
  { key: "unscheduled", label: "Unscheduled" },
];

const SORT_OPTIONS = [
  { key: "next_due_at", label: "Next due" },
  { key: "asset_name", label: "Asset" },
  { key: "last_performed_at", label: "Last performed" },
];

function todayISO() {
  return new Date().toISOString().slice(0, 10);
}

function compareForSort(a, b, key, direction) {
  const av = a[key];
  const bv = b[key];
  if (av == null && bv == null) return 0;
  if (av == null) return 1; // items missing a date always sort last
  if (bv == null) return -1;

  const cmp = key === "asset_name" ? av.localeCompare(bv) : av < bv ? -1 : av > bv ? 1 : 0;
  return direction === "asc" ? cmp : -cmp;
}

const { forecast, loadForecast } = useForecast();

const error = ref(null);
const completionDates = reactive({});
const statusFilter = ref("all");
const sortKey = ref("next_due_at");
const sortDirection = ref("asc");

onMounted(() => {
  loadForecast();
});

function dateFor(itemId) {
  return completionDates[itemId] ?? todayISO();
}

function handleDateChange(itemId, event) {
  completionDates[itemId] = event.target.value;
}

async function handleLogCompletion(item) {
  error.value = null;
  try {
    await api.post("/work-orders", {
      asset_id: item.asset_id,
      maintenance_plan_id: item.id,
      work_type: "preventive",
      performed_at: dateFor(item.id),
      description: item.name,
    });
    loadForecast();
  } catch (err) {
    error.value = err.message;
  }
}

function toggleSortDirection() {
  sortDirection.value = sortDirection.value === "asc" ? "desc" : "asc";
}

const visibleForecast = computed(() => {
  const filtered =
    statusFilter.value === "all"
      ? forecast.value
      : forecast.value.filter((f) => f.status === statusFilter.value);
  return [...filtered].sort((a, b) => compareForSort(a, b, sortKey.value, sortDirection.value));
});

function statusCount(status) {
  return status === "all"
    ? forecast.value.length
    : forecast.value.filter((f) => f.status === status).length;
}

const overdueCount = computed(() => forecast.value.filter((f) => f.status === "overdue").length);
const dueSoonCount = computed(() => forecast.value.filter((f) => f.status === "due_soon").length);
// Independent of status (PLAN.md §4.1.4) — a plan that's otherwise "ok" can still
// have a supply running low ahead of its next scheduled execution.
const missingSupplyCount = computed(
  () => forecast.value.filter((f) => f.missing_supplies?.length > 0).length
);

function missingSupplyLabel(f) {
  return f.missing_supplies.map((s) => `${s.name} (${s.quantity_in_stock}/${s.default_quantity})`).join(", ");
}

function intervalLabel(f) {
  const parts = [];
  if (f.interval_months != null) parts.push(`${f.interval_months} mo`);
  if (f.interval_meter != null) parts.push(`${f.interval_meter} meter`);
  return parts.join(" / ") || "—";
}

function dueLabel(f) {
  if (f.next_due_at == null && f.next_due_meter == null) return "—";
  const parts = [];
  if (f.next_due_at) parts.push(f.next_due_at);
  if (f.next_due_meter != null) parts.push(`(${f.next_due_meter})`);
  return parts.join(" ");
}
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <section class="page-header">
      <div>
        <h1>Maintenance Forecast</h1>
        <p class="muted">A calm look ahead at routine checkups and upcoming maintenance.</p>
      </div>
    </section>

    <section class="stat-strip" aria-label="Forecast summary">
      <article class="stat-card">
        <header>
          <span>Overdue</span>
          <span class="material-symbols-outlined" aria-hidden="true">warning</span>
        </header>
        <div class="stat-value">{{ overdueCount }}</div>
      </article>
      <article class="stat-card">
        <header>
          <span>Due soon</span>
          <span class="material-symbols-outlined" aria-hidden="true">schedule</span>
        </header>
        <div class="stat-value">{{ dueSoonCount }}</div>
      </article>
      <article class="stat-card">
        <header>
          <span>Low-stock supplies</span>
          <span class="material-symbols-outlined" aria-hidden="true">inventory_2</span>
        </header>
        <div class="stat-value">{{ missingSupplyCount }}</div>
      </article>
    </section>

    <div class="card">
      <h2>Maintenance forecast</h2>
      <p v-if="forecast.length === 0" class="muted">No maintenance items registered yet.</p>
      <template v-else>
        <div class="list-toolbar">
          <div class="chip-group" role="group" aria-label="Status filters">
            <button
              type="button"
              class="filter-chip"
              :class="{ active: statusFilter === 'all' }"
              :aria-pressed="statusFilter === 'all'"
              @click="statusFilter = 'all'"
            >
              All ({{ statusCount("all") }})
            </button>
            <button
              v-for="opt in STATUS_FILTER_OPTIONS"
              :key="opt.key"
              type="button"
              class="filter-chip"
              :class="{ active: statusFilter === opt.key }"
              :aria-pressed="statusFilter === opt.key"
              @click="statusFilter = opt.key"
            >
              {{ opt.label }} ({{ statusCount(opt.key) }})
            </button>
          </div>

          <div class="list-toolbar-controls">
            <div class="sort-control">
              <label class="sr-only" for="forecast-sort">Sort by</label>
              <select id="forecast-sort" v-model="sortKey">
                <option v-for="opt in SORT_OPTIONS" :key="opt.key" :value="opt.key">{{ opt.label }}</option>
              </select>
              <button
                type="button"
                class="sort-direction-toggle"
                :aria-label="sortDirection === 'asc' ? 'Sort ascending' : 'Sort descending'"
                @click="toggleSortDirection"
              >
                {{ sortDirection === "asc" ? "▲" : "▼" }}
              </button>
            </div>
          </div>
        </div>

        <p v-if="visibleForecast.length === 0" class="muted">No maintenance items match your filters.</p>
        <div v-else class="forecast-list">
          <article v-for="f in visibleForecast" :key="f.id" class="forecast-card">
            <div class="forecast-card-main">
              <span class="forecast-icon" :class="`status-icon-${f.status}`">
                <span class="material-symbols-outlined" aria-hidden="true">{{ STATUS_ICONS[f.status] }}</span>
              </span>
              <div>
                <div class="forecast-card-title">
                  <h3>{{ f.name }}</h3>
                  <span class="status-badge" :class="`status-${f.status}`">{{ STATUS_LABELS[f.status] }}</span>
                </div>
                <p class="muted">{{ f.asset_name }} · {{ intervalLabel(f) }}</p>
                <p v-if="f.missing_supplies?.length > 0" class="muted supply-warning" title="Low on stock">
                  ⚠ {{ missingSupplyLabel(f) }}
                </p>
              </div>
            </div>

            <div class="forecast-card-actions">
              <div class="forecast-dates muted">
                <span>Next due: {{ dueLabel(f) }}</span>
                <span>Last: {{ f.last_performed_at || "never" }}</span>
              </div>
              <div class="row-actions">
                <input type="date" :value="dateFor(f.id)" @input="handleDateChange(f.id, $event)" />
                <button class="primary" @click="handleLogCompletion(f)">
                  <span class="material-symbols-outlined" aria-hidden="true">check_circle</span>
                  Log
                </button>
              </div>
            </div>
          </article>
        </div>
      </template>
    </div>
  </div>
</template>
