<script setup>
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../api/client.js";
import { workTypeBadgeClass, workTypeLabel } from "../utils/workOrderDisplay.js";

const WORK_TYPES = ["preventive", "corrective", "upgrade"];
const WORK_TYPE_ICONS = { preventive: "event_repeat", corrective: "build", upgrade: "upgrade" };

const TYPE_FILTER_OPTIONS = [
  { key: "preventive", label: "Preventive" },
  { key: "corrective", label: "Corrective" },
  { key: "upgrade", label: "Upgrade" },
];

const SORT_OPTIONS = [
  { key: "performed_at", label: "Date" },
  { key: "asset_name", label: "Asset" },
  { key: "cost", label: "Cost" },
];

const emptyForm = {
  asset_id: "",
  maintenance_plan_id: "",
  provider_id: "",
  work_type: "corrective",
  performed_at: "",
  meter_at_execution: "",
  description: "",
  cost: "",
  extends_life_months: "",
  notes: "",
};

const workOrders = ref([]);
const assets = ref([]);
const locations = ref([]);
const maintenancePlans = ref([]);
const providers = ref([]);
const supplies = ref([]);
const form = reactive({ ...emptyForm });
const supplyUsages = reactive([]);
const editingId = ref(null);
const error = ref(null);
// Controls the slide-over drawer (PLAN.md §6, Fase 5) — same convention as
// Maintenance Plans/Supplies; the mockup's own Work Orders drawer uses this same
// right-anchored shape rather than a centered modal, so this page adopted it too.
const showForm = ref(false);
const receiptFile = ref(null);
// Bumped on reset/edit so the file <input> remounts and visually clears — browsers
// don't let JS set a file input's displayed value, only recreating the element does.
const fileInputResetKey = ref(0);
const typeFilter = ref("all");
const searchQuery = ref("");
const sortKey = ref("performed_at");
const sortDirection = ref("desc");

function load() {
  api
    .get("/work-orders")
    .then((data) => {
      workOrders.value = data;
    })
    .catch((e) => {
      error.value = e.message;
    });
  api.get("/assets").then((data) => (assets.value = data));
  api.get("/locations").then((data) => (locations.value = data));
  api.get("/maintenance-plans").then((data) => (maintenancePlans.value = data));
  api.get("/service-providers").then((data) => (providers.value = data));
  api.get("/supplies").then((data) => (supplies.value = data));
}

const route = useRoute();
const router = useRouter();

// The Almanac's "Log work order" links here as /work-orders?asset=<id>: open the drawer
// with that asset preselected. The query is dropped once consumed so it can't reopen.
function openNewFromQuery() {
  const assetId = route.query.asset;
  if (!assetId) return;
  openNewForm();
  form.asset_id = String(assetId);
  router.replace({ path: route.path });
}

onMounted(() => {
  load();
  openNewFromQuery();
});

const plansForAsset = computed(() =>
  maintenancePlans.value.filter((plan) => String(plan.asset_id) === String(form.asset_id))
);

const editingWorkOrder = computed(() =>
  editingId.value ? workOrders.value.find((w) => w.id === editingId.value) : null
);

// flush: "sync" matters here, same as the old ExtraordinaryMaintenancesPage: handleEdit()
// below sets asset_id and then maintenance_plan_id in the same synchronous block, and the
// default deferred flush would run this watcher afterward and wipe the value back out.
watch(
  () => form.asset_id,
  () => {
    form.maintenance_plan_id = "";
  },
  { flush: "sync" }
);

function resetForm() {
  Object.assign(form, emptyForm);
  supplyUsages.splice(0, supplyUsages.length);
  editingId.value = null;
  receiptFile.value = null;
  fileInputResetKey.value++;
}

function openNewForm() {
  resetForm();
  showForm.value = true;
}

function closeForm() {
  resetForm();
  showForm.value = false;
}

async function uploadSelectedReceipt(workOrderId) {
  if (receiptFile.value) {
    await api.upload(`/work-orders/${workOrderId}/receipt`, receiptFile.value);
  }
}

function onReceiptFileChange(event) {
  receiptFile.value = event.target.files[0] || null;
}

async function handleRemoveReceipt() {
  if (!editingId.value) return;
  error.value = null;
  try {
    await api.del(`/work-orders/${editingId.value}/receipt`);
    load();
  } catch (err) {
    error.value = err.message;
  }
}

// disposition "inline" opens the file in the browser's own viewer (new tab);
// "attachment" forces a save-as download instead.
function receiptUrl(workOrderId, disposition = "inline") {
  return api.url(`/work-orders/${workOrderId}/receipt?disposition=${disposition}`);
}

function addSupplyUsageRow() {
  supplyUsages.push({ supply_id: "", quantity_used: "1" });
}

function removeSupplyUsageRow(index) {
  supplyUsages.splice(index, 1);
}

function decrementUsageQuantity(index) {
  const current = Number(supplyUsages[index].quantity_used) || 1;
  supplyUsages[index].quantity_used = String(Math.max(1, current - 1));
}

function incrementUsageQuantity(index) {
  const current = Number(supplyUsages[index].quantity_used) || 1;
  supplyUsages[index].quantity_used = String(current + 1);
}

async function handleSubmit() {
  error.value = null;
  const payload = {
    asset_id: Number(form.asset_id),
    maintenance_plan_id: form.maintenance_plan_id ? Number(form.maintenance_plan_id) : null,
    provider_id: form.provider_id ? Number(form.provider_id) : null,
    work_type: form.work_type,
    performed_at: form.performed_at,
    meter_at_execution: form.meter_at_execution === "" ? null : Number(form.meter_at_execution),
    description: form.description,
    cost: form.cost === "" ? "0.00" : form.cost,
    extends_life_months: form.extends_life_months === "" ? null : Number(form.extends_life_months),
    notes: form.notes || null,
    supply_usages: supplyUsages
      .filter((usage) => usage.supply_id !== "")
      .map((usage) => ({
        supply_id: Number(usage.supply_id),
        quantity_used: Number(usage.quantity_used),
      })),
  };
  try {
    let workOrderId = editingId.value;
    if (editingId.value) {
      await api.put(`/work-orders/${editingId.value}`, payload);
    } else {
      const created = await api.post("/work-orders", payload);
      workOrderId = created.id;
    }
    await uploadSelectedReceipt(workOrderId);
    closeForm();
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function handleEdit(workOrder) {
  showForm.value = true;
  editingId.value = workOrder.id;
  form.asset_id = String(workOrder.asset_id);
  form.maintenance_plan_id = workOrder.maintenance_plan_id
    ? String(workOrder.maintenance_plan_id)
    : "";
  form.provider_id = workOrder.provider_id ? String(workOrder.provider_id) : "";
  form.work_type = workOrder.work_type;
  form.performed_at = workOrder.performed_at;
  form.meter_at_execution = workOrder.meter_at_execution ?? "";
  form.description = workOrder.description;
  form.cost = workOrder.cost ?? "";
  form.extends_life_months = workOrder.extends_life_months ?? "";
  form.notes = workOrder.notes || "";
  supplyUsages.splice(0, supplyUsages.length);
  for (const usage of workOrder.supply_usages) {
    supplyUsages.push({
      supply_id: String(usage.supply_id),
      quantity_used: String(usage.quantity_used),
    });
  }
  receiptFile.value = null;
  fileInputResetKey.value++;
}

async function handleDelete(id) {
  if (!confirm("Delete this work order?")) return;
  error.value = null;
  try {
    await api.del(`/work-orders/${id}`);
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
  if (locationId == null) return null;
  return locations.value.find((l) => l.id === locationId)?.name || null;
}

function planName(id) {
  if (!id) return null;
  return maintenancePlans.value.find((p) => p.id === id)?.name || null;
}

function providerName(id) {
  if (!id) return null;
  return providers.value.find((p) => p.id === id)?.name || null;
}

// The DS mockup gives each work order a short title plus a detail line; this app's
// model only has one free-text description, so it doubles as the card's title.
function detailLine(workOrder) {
  const parts = [
    assetLocationName(workOrder.asset_id),
    planName(workOrder.maintenance_plan_id) ? `Plan: ${planName(workOrder.maintenance_plan_id)}` : null,
    providerName(workOrder.provider_id) ? `Provider: ${providerName(workOrder.provider_id)}` : null,
    workOrder.meter_at_execution != null ? `Meter: ${workOrder.meter_at_execution}` : null,
  ].filter(Boolean);
  return parts.join(" · ");
}

function matchesSearch(workOrder, query) {
  if (!query) return true;
  const haystack = [
    workOrder.description,
    workOrder.notes,
    assetName(workOrder.asset_id),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return haystack.includes(query);
}

function typeCount(filter) {
  return workOrders.value.filter((w) => filter === "all" || w.work_type === filter).length;
}

function sortValue(workOrder, key) {
  return key === "asset_name" ? assetName(workOrder.asset_id) : workOrder[key];
}

function compareWorkOrders(a, b, key, direction) {
  const av = sortValue(a, key);
  const bv = sortValue(b, key);
  if (av == null && bv == null) return 0;
  if (av == null) return 1; // work orders missing the sorted field always sort last
  if (bv == null) return -1;

  const cmp = typeof av === "string" ? av.localeCompare(bv) : av < bv ? -1 : av > bv ? 1 : 0;
  return direction === "asc" ? cmp : -cmp;
}

function toggleSortDirection() {
  sortDirection.value = sortDirection.value === "asc" ? "desc" : "asc";
}

const visibleWorkOrders = computed(() => {
  const query = searchQuery.value.trim().toLowerCase();
  const filtered = workOrders.value.filter(
    (w) => (typeFilter.value === "all" || w.work_type === typeFilter.value) && matchesSearch(w, query)
  );
  return [...filtered].sort((a, b) => compareWorkOrders(a, b, sortKey.value, sortDirection.value));
});

// The mockup's "Open or scheduled" / "Completed" stats imply work orders can be
// scheduled for the future; this app's model has no status field — every work
// order is an immutable record of work already performed on `performed_at`. So
// these stats are adapted to what's actually computable: a total count, a
// recent-activity count, and the real cost sum.
const past90DaysCount = computed(() => {
  const cutoff = Date.now() - 90 * 24 * 60 * 60 * 1000;
  return workOrders.value.filter((w) => new Date(w.performed_at).getTime() >= cutoff).length;
});

const totalSpent = computed(() =>
  workOrders.value.reduce((sum, w) => sum + Number(w.cost || 0), 0)
);
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <section class="page-header">
      <div>
        <h1>Work Orders</h1>
        <p class="muted">A clean log of repairs, routine work, receipts, and supplies used around the house.</p>
      </div>
      <button type="button" class="primary" @click="openNewForm">
        <span class="material-symbols-outlined" aria-hidden="true">add</span>
        New work order
      </button>
    </section>

    <section class="stat-strip" aria-label="Work orders summary">
      <article class="stat-card">
        <header>
          <span>Total work orders</span>
          <span class="material-symbols-outlined" aria-hidden="true">build</span>
        </header>
        <div class="stat-value">{{ workOrders.length }}</div>
      </article>
      <article class="stat-card">
        <header>
          <span>Past 90 days</span>
          <span class="material-symbols-outlined" aria-hidden="true">task_alt</span>
        </header>
        <div class="stat-value">{{ past90DaysCount }}</div>
      </article>
      <article class="stat-card">
        <header>
          <span>Total spent</span>
          <span class="material-symbols-outlined" aria-hidden="true">payments</span>
        </header>
        <div class="stat-value">{{ totalSpent.toFixed(2) }}</div>
      </article>
    </section>

    <div class="card">
      <h2>Work orders</h2>
      <p v-if="workOrders.length === 0" class="muted">No work orders yet.</p>
      <template v-else>
        <div class="list-toolbar">
          <div class="chip-group" role="group" aria-label="Work type filters">
            <button
              type="button"
              class="filter-chip"
              :class="{ active: typeFilter === 'all' }"
              :aria-pressed="typeFilter === 'all'"
              @click="typeFilter = 'all'"
            >
              All ({{ typeCount("all") }})
            </button>
            <button
              v-for="opt in TYPE_FILTER_OPTIONS"
              :key="opt.key"
              type="button"
              class="filter-chip"
              :class="{ active: typeFilter === opt.key }"
              :aria-pressed="typeFilter === opt.key"
              @click="typeFilter = opt.key"
            >
              {{ opt.label }} ({{ typeCount(opt.key) }})
            </button>
          </div>

          <div class="list-toolbar-controls">
            <label class="search-field">
              <span class="sr-only">Search work orders</span>
              <span class="material-symbols-outlined" aria-hidden="true">search</span>
              <input v-model="searchQuery" type="search" placeholder="Search by description, asset, or notes..." />
            </label>
            <div class="sort-control">
              <label class="sr-only" for="wo-sort">Sort by</label>
              <select id="wo-sort" v-model="sortKey">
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

        <p v-if="visibleWorkOrders.length === 0" class="muted">No work orders match your filters.</p>
        <div v-else class="wo-list">
          <article v-for="wo in visibleWorkOrders" :key="wo.id" class="wo-card">
            <div class="wo-card-main">
              <div class="wo-card-title">
                <span class="material-symbols-outlined" aria-hidden="true">{{ WORK_TYPE_ICONS[wo.work_type] }}</span>
                <h3>{{ wo.description }}</h3>
                <span :class="workTypeBadgeClass(wo.work_type)">{{ workTypeLabel(wo.work_type) }}</span>
              </div>
              <p class="muted">{{ assetName(wo.asset_id) }}<template v-if="detailLine(wo)"> · {{ detailLine(wo) }}</template></p>
            </div>
            <div class="wo-card-trailing">
              <span v-if="wo.receipt_original_name" class="wo-receipt-flag">
                <span class="material-symbols-outlined" aria-hidden="true">receipt</span>
                Receipt
              </span>
              <span class="muted">{{ wo.performed_at }}</span>
              <span>{{ Number(wo.cost).toFixed(2) }}</span>
              <div class="card-actions">
                <button type="button" class="pill" @click="handleEdit(wo)">Edit</button>
                <button
                  type="button"
                  class="icon-button danger"
                  :aria-label="`Delete ${wo.description}`"
                  :title="`Delete ${wo.description}`"
                  @click="handleDelete(wo.id)"
                >
                  <span class="material-symbols-outlined" aria-hidden="true">delete</span>
                </button>
              </div>
            </div>
          </article>
        </div>
      </template>
    </div>

    <div v-if="showForm" class="form-drawer-overlay" @click="closeForm">
      <div class="form-drawer open" @click.stop>
        <div class="form-drawer-header">
          <h2>{{ editingId ? "Edit work order" : "New work order" }}</h2>
          <button type="button" class="form-drawer-close" aria-label="Close" @click="closeForm">
            <span class="material-symbols-outlined" aria-hidden="true">close</span>
          </button>
        </div>
        <div class="form-drawer-body">
          <form @submit.prevent="handleSubmit">
            <div class="form-grid">
              <div class="field">
                <label>Asset *</label>
                <select v-model="form.asset_id" required>
                  <option value="" disabled>Select an asset</option>
                  <option v-for="a in assets" :key="a.id" :value="a.id">{{ a.name }}</option>
                </select>
              </div>
              <div class="field">
                <label>Maintenance plan (optional)</label>
                <select v-model="form.maintenance_plan_id" :disabled="!form.asset_id">
                  <option value="">None</option>
                  <option v-for="plan in plansForAsset" :key="plan.id" :value="plan.id">
                    {{ plan.name }}
                  </option>
                </select>
              </div>
              <div class="field">
                <label>Type *</label>
                <select v-model="form.work_type" required>
                  <option v-for="t in WORK_TYPES" :key="t" :value="t">{{ t }}</option>
                </select>
              </div>
              <div class="field">
                <label>Service provider (optional)</label>
                <select v-model="form.provider_id">
                  <option value="">None</option>
                  <option v-for="p in providers" :key="p.id" :value="p.id">{{ p.name }}</option>
                </select>
              </div>
              <div class="field">
                <label>Date *</label>
                <input type="date" v-model="form.performed_at" required />
              </div>
              <div class="field">
                <label>Cost (optional)</label>
                <input type="number" step="0.01" min="0" v-model="form.cost" placeholder="0.00" />
              </div>
              <div class="field">
                <label>Meter reading at execution (optional)</label>
                <input type="number" step="1" min="0" v-model="form.meter_at_execution" />
              </div>
              <div v-if="form.work_type === 'upgrade'" class="field">
                <label>Extends useful life, in months (optional)</label>
                <input type="number" step="1" min="0" v-model="form.extends_life_months" />
              </div>
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Description *</label>
              <textarea
                v-model="form.description"
                placeholder="What happened and what was done"
                required
              />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Notes (optional)</label>
              <textarea v-model="form.notes" />
            </div>

            <div class="field" style="margin-bottom: 0.75rem">
              <label>Receipt (optional, PDF or photo)</label>
              <div v-if="editingWorkOrder?.receipt_original_name" class="row-actions">
                <a :href="receiptUrl(editingId)" target="_blank">
                  {{ editingWorkOrder.receipt_original_name }}
                </a>
                <a :href="receiptUrl(editingId, 'attachment')">Download</a>
                <button type="button" class="danger" @click="handleRemoveReceipt">Remove</button>
              </div>
              <input
                :key="`receipt-${fileInputResetKey}`"
                type="file"
                accept="application/pdf,image/jpeg,image/png"
                capture="environment"
                @change="onReceiptFileChange"
              />
            </div>

            <div class="field" style="margin-bottom: 0.75rem">
              <label>Supplies used (optional)</label>
              <div v-for="(usage, index) in supplyUsages" :key="index" class="form-grid">
                <div class="field">
                  <select v-model="usage.supply_id">
                    <option value="" disabled>Select a supply</option>
                    <option v-for="s in supplies" :key="s.id" :value="s.id">{{ s.name }}</option>
                  </select>
                </div>
                <div class="field">
                  <div class="stepper">
                    <button type="button" @click="decrementUsageQuantity(index)">-</button>
                    <input type="number" min="1" v-model="usage.quantity_used" />
                    <button type="button" @click="incrementUsageQuantity(index)">+</button>
                  </div>
                </div>
                <div class="field">
                  <button type="button" @click="removeSupplyUsageRow(index)">Remove</button>
                </div>
              </div>
              <button type="button" @click="addSupplyUsageRow">Add supply</button>
            </div>

            <div class="form-actions">
              <button type="submit" class="primary">
                {{ editingId ? "Save changes" : "Add work order" }}
              </button>
              <button type="button" @click="closeForm">Cancel</button>
            </div>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>
