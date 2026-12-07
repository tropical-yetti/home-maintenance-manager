<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { api } from "../api/client.js";

const emptyForm = {
  name: "",
  sku: "",
  description: "",
  unit: "",
  quantity_in_stock: "",
  unit_cost: "",
};

const STOCK_FILTER_OPTIONS = [
  { key: "out_of_stock", label: "Out of stock" },
  { key: "in_stock", label: "In stock" },
  { key: "untracked", label: "Untracked" },
];

const SORT_OPTIONS = [
  { key: "name", label: "Name" },
  { key: "sku", label: "SKU" },
  { key: "quantity_in_stock", label: "Quantity in stock" },
  { key: "unit_cost", label: "Unit cost" },
];

const supplies = ref([]);
// Read-only: which supplies are referenced by at least one maintenance plan (PLAN.md
// §3.5's MaintenancePlanSupply) — this page has no UI for managing those links (that
// stays API-only per the existing decision), just a count of how many supplies have one.
const linkedSupplyIds = ref(new Set());
const form = reactive({ ...emptyForm });
const editingId = ref(null);
const error = ref(null);
// Controls the slide-over drawer (PLAN.md §6, Fase 5) — same convention introduced
// for Maintenance Plans.
const showForm = ref(false);
const stockFilter = ref("all");
const searchQuery = ref("");
const sortKey = ref("name");
const sortDirection = ref("asc");

function load() {
  api
    .get("/supplies")
    .then((data) => {
      supplies.value = data;
    })
    .catch((e) => {
      error.value = e.message;
    });
  api.get("/maintenance-plan-supplies").then((data) => {
    linkedSupplyIds.value = new Set(data.map((link) => link.supply_id));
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
  const payload = {
    name: form.name,
    sku: form.sku || null,
    description: form.description || null,
    unit: form.unit || null,
    quantity_in_stock: form.quantity_in_stock === "" ? null : Number(form.quantity_in_stock),
    unit_cost: form.unit_cost === "" ? null : Number(form.unit_cost),
  };
  try {
    if (editingId.value) {
      await api.put(`/supplies/${editingId.value}`, payload);
    } else {
      await api.post("/supplies", payload);
    }
    closeForm();
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function handleEdit(supply) {
  showForm.value = true;
  editingId.value = supply.id;
  form.name = supply.name;
  form.sku = supply.sku || "";
  form.description = supply.description || "";
  form.unit = supply.unit || "";
  form.quantity_in_stock = supply.quantity_in_stock ?? "";
  form.unit_cost = supply.unit_cost ?? "";
}

async function handleDelete(id) {
  if (!confirm("Delete this supply?")) return;
  error.value = null;
  try {
    await api.del(`/supplies/${id}`);
    load();
  } catch (err) {
    error.value = err.message;
  }
}

async function adjustQuantity(supply, delta) {
  const next = Math.max(0, (supply.quantity_in_stock ?? 0) + delta);
  error.value = null;
  try {
    await api.put(`/supplies/${supply.id}`, {
      name: supply.name,
      sku: supply.sku,
      description: supply.description,
      unit: supply.unit,
      quantity_in_stock: next,
      unit_cost: supply.unit_cost,
    });
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function stockStatus(supply) {
  if (supply.quantity_in_stock == null) return "untracked";
  return supply.quantity_in_stock === 0 ? "out_of_stock" : "in_stock";
}

function stockBadgeClass(supply) {
  const status = stockStatus(supply);
  if (status === "out_of_stock") return "status-overdue";
  if (status === "untracked") return "status-unscheduled";
  return "status-ok";
}

function stockBadgeLabel(supply) {
  const status = stockStatus(supply);
  return status === "out_of_stock" ? "Out of stock" : status === "untracked" ? "Untracked" : "In stock";
}

function matchesSearch(supply, query) {
  if (!query) return true;
  const haystack = [supply.name, supply.sku, supply.description].filter(Boolean).join(" ").toLowerCase();
  return haystack.includes(query);
}

function stockCount(filter) {
  return supplies.value.filter((s) => filter === "all" || stockStatus(s) === filter).length;
}

function compareSupplies(a, b, key, direction) {
  const av = a[key];
  const bv = b[key];
  if (av == null && bv == null) return 0;
  if (av == null) return 1; // supplies missing the sorted field always sort last
  if (bv == null) return -1;

  const cmp = typeof av === "string" ? av.localeCompare(bv) : av < bv ? -1 : av > bv ? 1 : 0;
  return direction === "asc" ? cmp : -cmp;
}

function toggleSortDirection() {
  sortDirection.value = sortDirection.value === "asc" ? "desc" : "asc";
}

const visibleSupplies = computed(() => {
  const query = searchQuery.value.trim().toLowerCase();
  const filtered = supplies.value.filter(
    (s) => (stockFilter.value === "all" || stockStatus(s) === stockFilter.value) && matchesSearch(s, query)
  );
  return [...filtered].sort((a, b) => compareSupplies(a, b, sortKey.value, sortDirection.value));
});

const outOfStockCount = computed(() => stockCount("out_of_stock"));
const linkedToPlansCount = computed(
  () => supplies.value.filter((s) => linkedSupplyIds.value.has(s.id)).length
);
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <section class="page-header">
      <div>
        <h1>Supplies &amp; Consumables</h1>
        <p class="muted">Filters, cleaning tablets, and spare parts ready whenever a routine comes due.</p>
      </div>
      <button type="button" class="primary" @click="openNewForm">
        <span class="material-symbols-outlined" aria-hidden="true">add</span>
        Add supply
      </button>
    </section>

    <section class="stat-strip" aria-label="Supplies summary">
      <article class="stat-card">
        <header>
          <span>Tracked items</span>
          <span class="material-symbols-outlined" aria-hidden="true">package_2</span>
        </header>
        <div class="stat-value">{{ supplies.length }}</div>
      </article>
      <article class="stat-card">
        <header>
          <span>Out of stock</span>
          <span class="material-symbols-outlined" aria-hidden="true">shopping_bag</span>
        </header>
        <div class="stat-value">{{ outOfStockCount }}</div>
      </article>
      <article class="stat-card">
        <header>
          <span>Linked to plans</span>
          <span class="material-symbols-outlined" aria-hidden="true">link</span>
        </header>
        <div class="stat-value">{{ linkedToPlansCount }}</div>
      </article>
    </section>

    <div class="card">
      <h2>Supplies</h2>
      <p v-if="supplies.length === 0" class="muted">No supplies yet.</p>
      <template v-else>
        <div class="list-toolbar">
          <div class="chip-group" role="group" aria-label="Stock status filters">
            <button
              type="button"
              class="filter-chip"
              :class="{ active: stockFilter === 'all' }"
              :aria-pressed="stockFilter === 'all'"
              @click="stockFilter = 'all'"
            >
              All ({{ stockCount("all") }})
            </button>
            <button
              v-for="opt in STOCK_FILTER_OPTIONS"
              :key="opt.key"
              type="button"
              class="filter-chip"
              :class="{ active: stockFilter === opt.key }"
              :aria-pressed="stockFilter === opt.key"
              @click="stockFilter = opt.key"
            >
              {{ opt.label }} ({{ stockCount(opt.key) }})
            </button>
          </div>

          <div class="list-toolbar-controls">
            <label class="search-field">
              <span class="sr-only">Search supplies</span>
              <span class="material-symbols-outlined" aria-hidden="true">search</span>
              <input v-model="searchQuery" type="search" placeholder="Search by name, SKU, or description..." />
            </label>
            <div class="sort-control">
              <label class="sr-only" for="supply-sort">Sort by</label>
              <select id="supply-sort" v-model="sortKey">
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

        <p v-if="visibleSupplies.length === 0" class="muted">No supplies match your filters.</p>
        <div v-else class="asset-grid">
          <article v-for="s in visibleSupplies" :key="s.id" class="asset-card">
            <header class="asset-card-header">
              <div>
                <h3>{{ s.name }}</h3>
                <p v-if="s.sku" class="muted">SKU: {{ s.sku }}</p>
              </div>
              <span class="status-badge" :class="stockBadgeClass(s)">{{ stockBadgeLabel(s) }}</span>
            </header>

            <div class="asset-card-body">
              <p v-if="s.unit_cost != null" class="muted">Unit cost: {{ Number(s.unit_cost).toFixed(2) }}</p>
              <p v-if="s.description" class="muted">{{ s.description }}</p>
            </div>

            <footer class="asset-card-footer">
              <div class="qty-stepper">
                <span class="muted">On hand</span>
                <button
                  type="button"
                  aria-label="Decrease quantity"
                  :disabled="s.quantity_in_stock == null"
                  @click="adjustQuantity(s, -1)"
                >
                  −
                </button>
                <span class="qty-value">{{ s.quantity_in_stock ?? "—" }} {{ s.unit || "" }}</span>
                <button
                  type="button"
                  aria-label="Increase quantity"
                  :disabled="s.quantity_in_stock == null"
                  @click="adjustQuantity(s, 1)"
                >
                  +
                </button>
              </div>
              <div class="card-actions">
                <button type="button" class="pill" @click="handleEdit(s)">Edit</button>
                <button
                  type="button"
                  class="icon-button danger"
                  :aria-label="`Delete ${s.name}`"
                  :title="`Delete ${s.name}`"
                  @click="handleDelete(s.id)"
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
          <h2>{{ editingId ? "Edit supply" : "New supply item" }}</h2>
          <button type="button" class="form-drawer-close" aria-label="Close" @click="closeForm">
            <span class="material-symbols-outlined" aria-hidden="true">close</span>
          </button>
        </div>
        <div class="form-drawer-body">
          <form @submit.prevent="handleSubmit">
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Name *</label>
              <input v-model="form.name" required />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>SKU (optional)</label>
              <input v-model="form.sku" />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Unit (optional)</label>
              <input v-model="form.unit" placeholder="e.g. unit, liter, pack" />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Quantity in stock (optional)</label>
              <input type="number" min="0" v-model="form.quantity_in_stock" />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Unit cost (optional)</label>
              <input type="number" min="0" step="0.01" v-model="form.unit_cost" />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Description (optional)</label>
              <textarea v-model="form.description" />
            </div>
            <div class="form-actions">
              <button type="submit" class="primary">
                {{ editingId ? "Save changes" : "Add supply" }}
              </button>
              <button type="button" @click="closeForm">Cancel</button>
            </div>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>
