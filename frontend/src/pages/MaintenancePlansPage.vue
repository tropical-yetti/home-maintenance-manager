<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { api } from "../api/client.js";

const emptyForm = {
  asset_id: "",
  sku: "",
  name: "",
  description: "",
  interval_months: "",
  interval_meter: "",
  estimated_cost: "",
};

const CADENCE_FILTER_OPTIONS = [
  { key: "time", label: "Time-based" },
  { key: "meter", label: "Meter-based" },
  { key: "missing_estimate", label: "Missing estimate" },
];

const SORT_OPTIONS = [
  { key: "name", label: "Name" },
  { key: "asset_name", label: "Asset" },
  { key: "interval_months", label: "Interval (months)" },
  { key: "estimated_cost", label: "Estimated cost" },
  { key: "last_performed_at", label: "Last performed" },
];

const plans = ref([]);
const assets = ref([]);
const locations = ref([]);
const form = reactive({ ...emptyForm });
const editingId = ref(null);
const error = ref(null);
// Controls the slide-over drawer (PLAN.md §6, Fase 5) — the form is only ever
// rendered while this is true, same open/close convention as the Work Order sheet.
const showForm = ref(false);
const cadenceFilter = ref("all");
const sortKey = ref("name");
const sortDirection = ref("asc");

function load() {
  api
    .get("/maintenance-plans")
    .then((data) => {
      plans.value = data;
    })
    .catch((e) => {
      error.value = e.message;
    });
  api
    .get("/assets")
    .then((data) => {
      assets.value = data;
    })
    .catch((e) => {
      error.value = e.message;
    });
  api.get("/locations").then((data) => {
    locations.value = data;
  });
}

onMounted(load);

function resetForm() {
  Object.assign(form, emptyForm);
  editingId.value = null;
}

function openNewForm() {
  resetForm();
  showForm.value = true;
}

function closeForm() {
  resetForm();
  showForm.value = false;
}

async function handleSubmit() {
  error.value = null;
  if (form.interval_months === "" && form.interval_meter === "") {
    error.value = "Set at least one of interval (months) or interval (meter).";
    return;
  }
  const payload = {
    asset_id: Number(form.asset_id),
    sku: form.sku || null,
    name: form.name,
    description: form.description || null,
    interval_months: form.interval_months === "" ? null : Number(form.interval_months),
    interval_meter: form.interval_meter === "" ? null : Number(form.interval_meter),
    estimated_cost: form.estimated_cost === "" ? null : form.estimated_cost,
  };
  try {
    if (editingId.value) {
      await api.put(`/maintenance-plans/${editingId.value}`, payload);
    } else {
      await api.post("/maintenance-plans", payload);
    }
    closeForm();
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function handleEdit(plan) {
  showForm.value = true;
  editingId.value = plan.id;
  form.asset_id = String(plan.asset_id);
  form.sku = plan.sku || "";
  form.name = plan.name;
  form.description = plan.description || "";
  form.interval_months = plan.interval_months ?? "";
  form.interval_meter = plan.interval_meter ?? "";
  form.estimated_cost = plan.estimated_cost ?? "";
}

async function handleDelete(id) {
  if (!confirm("Delete this maintenance plan?")) return;
  error.value = null;
  try {
    await api.del(`/maintenance-plans/${id}`);
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function assetOf(id) {
  return assets.value.find((a) => a.id === id);
}

function assetName(id) {
  return assetOf(id)?.name || "—";
}

function assetLocationName(id) {
  const locationId = assetOf(id)?.location_id;
  if (locationId == null) return "—";
  return locations.value.find((l) => l.id === locationId)?.name || "—";
}

function intervalLabel(plan) {
  const parts = [];
  if (plan.interval_months != null) parts.push(`${plan.interval_months} mo`);
  if (plan.interval_meter != null) parts.push(`${plan.interval_meter} meter`);
  return parts.join(" / ") || "—";
}

function cadenceBadgeLabel(plan) {
  if (plan.interval_months != null && plan.interval_meter != null) return "Time + meter";
  return plan.interval_meter != null ? "Meter-based" : "Time-based";
}

function matchesCadenceFilter(plan, filter) {
  if (filter === "all") return true;
  if (filter === "time") return plan.interval_months != null;
  if (filter === "meter") return plan.interval_meter != null;
  if (filter === "missing_estimate") return plan.estimated_cost == null;
  return true;
}

function cadenceCount(filter) {
  return plans.value.filter((p) => matchesCadenceFilter(p, filter)).length;
}

function sortValue(plan, key) {
  return key === "asset_name" ? assetName(plan.asset_id) : plan[key];
}

function comparePlans(a, b, key, direction) {
  const av = sortValue(a, key);
  const bv = sortValue(b, key);
  if (av == null && bv == null) return 0;
  if (av == null) return 1; // plans missing the sorted field always sort last
  if (bv == null) return -1;

  const cmp = typeof av === "string" ? av.localeCompare(bv) : av < bv ? -1 : av > bv ? 1 : 0;
  return direction === "asc" ? cmp : -cmp;
}

function toggleSortDirection() {
  sortDirection.value = sortDirection.value === "asc" ? "desc" : "asc";
}

const visiblePlans = computed(() => {
  const filtered = plans.value.filter((p) => matchesCadenceFilter(p, cadenceFilter.value));
  return [...filtered].sort((a, b) => comparePlans(a, b, sortKey.value, sortDirection.value));
});

const missingEstimateCount = computed(() => cadenceCount("missing_estimate"));
const meterBasedCount = computed(() => cadenceCount("meter"));
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <section class="page-header">
      <div>
        <h1>Maintenance Plans</h1>
        <p class="muted">Recurring care routines that keep your home assets running smoothly.</p>
      </div>
      <button type="button" class="primary" @click="openNewForm">
        <span class="material-symbols-outlined" aria-hidden="true">add</span>
        New plan
      </button>
    </section>

    <section class="stat-strip" aria-label="Plans summary">
      <article class="stat-card">
        <header>
          <span>Total plans</span>
          <span class="material-symbols-outlined" aria-hidden="true">autorenew</span>
        </header>
        <div class="stat-value">{{ plans.length }}</div>
      </article>
      <article class="stat-card">
        <header>
          <span>Meter-based</span>
          <span class="material-symbols-outlined" aria-hidden="true">speed</span>
        </header>
        <div class="stat-value">{{ meterBasedCount }}</div>
      </article>
      <article class="stat-card">
        <header>
          <span>Missing cost estimate</span>
          <span class="material-symbols-outlined" aria-hidden="true">receipt_long</span>
        </header>
        <div class="stat-value">{{ missingEstimateCount }}</div>
      </article>
    </section>

    <div class="card">
      <h2>Maintenance plans</h2>
      <p v-if="plans.length === 0" class="muted">No maintenance plans yet.</p>
      <template v-else>
        <div class="list-toolbar">
          <div class="chip-group" role="group" aria-label="Cadence filters">
            <button
              type="button"
              class="filter-chip"
              :class="{ active: cadenceFilter === 'all' }"
              :aria-pressed="cadenceFilter === 'all'"
              @click="cadenceFilter = 'all'"
            >
              All ({{ cadenceCount("all") }})
            </button>
            <button
              v-for="opt in CADENCE_FILTER_OPTIONS"
              :key="opt.key"
              type="button"
              class="filter-chip"
              :class="{ active: cadenceFilter === opt.key }"
              :aria-pressed="cadenceFilter === opt.key"
              @click="cadenceFilter = opt.key"
            >
              {{ opt.label }} ({{ cadenceCount(opt.key) }})
            </button>
          </div>

          <div class="list-toolbar-controls">
            <div class="sort-control">
              <label class="sr-only" for="plan-sort">Sort by</label>
              <select id="plan-sort" v-model="sortKey">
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

        <p v-if="visiblePlans.length === 0" class="muted">No maintenance plans match your filters.</p>
        <div v-else class="plan-grid">
          <article v-for="plan in visiblePlans" :key="plan.id" class="plan-card">
            <header class="plan-card-header">
              <div>
                <h3>{{ plan.name }}</h3>
                <p class="muted">{{ assetName(plan.asset_id) }} · {{ assetLocationName(plan.asset_id) }}</p>
              </div>
              <span class="badge-neutral">{{ cadenceBadgeLabel(plan) }}</span>
            </header>

            <div class="plan-card-body">
              <p class="muted">Cadence: {{ intervalLabel(plan) }}</p>
              <p v-if="plan.sku" class="muted">SKU: {{ plan.sku }}</p>
              <p v-if="plan.estimated_cost != null" class="muted">
                Est. cost: {{ Number(plan.estimated_cost).toFixed(2) }}
              </p>
              <p v-if="plan.description" class="muted">{{ plan.description }}</p>
            </div>

            <footer class="plan-card-footer">
              <span class="muted">
                Last performed: {{ plan.last_performed_at || "never" }}
                <template v-if="plan.last_performed_meter != null">({{ plan.last_performed_meter }})</template>
              </span>
              <div class="card-actions">
                <button type="button" class="pill" @click="handleEdit(plan)">Edit</button>
                <button
                  type="button"
                  class="icon-button danger"
                  :aria-label="`Delete ${plan.name}`"
                  :title="`Delete ${plan.name}`"
                  @click="handleDelete(plan.id)"
                >
                  <span class="material-symbols-outlined" aria-hidden="true">delete</span>
                </button>
              </div>
            </footer>
          </article>
        </div>
      </template>
    </div>

    <div v-if="showForm" class="form-drawer-overlay" @click="closeForm">
      <div class="form-drawer open" @click.stop>
        <div class="form-drawer-header">
          <h2>{{ editingId ? "Edit maintenance plan" : "New maintenance plan" }}</h2>
          <button type="button" class="form-drawer-close" aria-label="Close" @click="closeForm">
            <span class="material-symbols-outlined" aria-hidden="true">close</span>
          </button>
        </div>
        <div class="form-drawer-body">
          <form @submit.prevent="handleSubmit">
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Asset *</label>
              <select v-model="form.asset_id" required>
                <option value="" disabled>Select an asset</option>
                <option v-for="a in assets" :key="a.id" :value="a.id">{{ a.name }}</option>
              </select>
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Name *</label>
              <input
                v-model="form.name"
                placeholder="e.g. Filter replacement, Washing"
                required
              />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>SKU (optional)</label>
              <input v-model="form.sku" />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Interval, in months (optional)</label>
              <input type="number" min="1" v-model="form.interval_months" />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Interval, in meter units (optional)</label>
              <input type="number" min="1" v-model="form.interval_meter" />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Estimated cost (optional)</label>
              <input
                type="number"
                step="0.01"
                min="0"
                v-model="form.estimated_cost"
                placeholder="Labor + parts, per occurrence"
              />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Description (optional)</label>
              <textarea v-model="form.description" />
            </div>
            <div class="form-actions">
              <button type="submit" class="primary">
                {{ editingId ? "Save changes" : "Add maintenance plan" }}
              </button>
              <button type="button" @click="closeForm">Cancel</button>
            </div>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>
