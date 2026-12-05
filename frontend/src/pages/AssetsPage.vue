<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { api } from "../api/client.js";

const emptyForm = {
  name: "",
  brand: "",
  model: "",
  description: "",
  category: "appliance",
  status: "active",
  location_id: "",
  parent_id: "",
  purchase_value: "",
  purchase_date: "",
  useful_life_months: "",
  warranty_expiry_date: "",
  replacement_value: "",
  residual_value: "0",
  current_meter: "",
  meter_unit: "",
};

const CATEGORIES = ["appliance", "building", "vehicle", "it_equipment", "other"];
const STATUSES = ["active", "in_maintenance", "retired"];

const SORT_OPTIONS = [
  { key: "name", label: "Name" },
  { key: "category", label: "Category" },
  { key: "replacement_value", label: "Replacement value" },
  { key: "warranty_expiry_date", label: "Warranty expiry" },
  { key: "pct_life_used", label: "% life used" },
];

const assets = ref([]);
const locations = ref([]);
const categoryFilter = ref("all");
const searchQuery = ref("");
const sortKey = ref("name");
const sortDirection = ref("asc");
const form = reactive({ ...emptyForm });
const editingId = ref(null);
const error = ref(null);
const instructionManualFile = ref(null);
const serviceManualFile = ref(null);
// Bumped on reset/edit so the file <input> elements remount and visually clear —
// browsers don't let JS set a file input's displayed value, only recreating the
// element does that.
const fileInputResetKey = ref(0);
// Controls the slide-over drawer (PLAN.md §6, Fase 5) — same convention as every
// other redesigned page; Assets kept its old always-visible form through Tarefa 3
// (done before this convention existed) and is retrofitted to it here.
const showForm = ref(false);

function load() {
  api
    .get("/assets")
    .then((data) => {
      assets.value = data;
    })
    .catch((e) => {
      error.value = e.message;
    });
  api
    .get("/locations")
    .then((data) => {
      locations.value = data;
    })
    .catch((e) => {
      error.value = e.message;
    });
}

onMounted(load);

const editingAsset = computed(() =>
  editingId.value ? assets.value.find((a) => a.id === editingId.value) : null
);

// An asset can't be its own parent — offer every other asset as a candidate.
const parentCandidates = computed(() =>
  assets.value.filter((a) => a.id !== editingId.value)
);

// Dynamic Asset form (PLAN.md §5.1): the meter/odometer fields are the one addition
// that's genuinely category-specific without being broadly useful elsewhere, so they're
// hidden by default outside "vehicle" — but never hidden once a value is already set
// (so editing an older asset from another category never hides its own data), and
// revealable on demand via meterFieldsManuallyShown (e.g. a generator categorized as
// "other" that still has an hour meter).
const meterFieldsManuallyShown = ref(false);
const showMeterFields = computed(
  () =>
    form.category === "vehicle" ||
    form.current_meter !== "" ||
    form.meter_unit !== "" ||
    meterFieldsManuallyShown.value
);

function resetForm() {
  Object.assign(form, emptyForm);
  editingId.value = null;
  instructionManualFile.value = null;
  serviceManualFile.value = null;
  meterFieldsManuallyShown.value = false;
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

async function uploadSelectedManuals(assetId) {
  if (instructionManualFile.value) {
    await api.upload(`/assets/${assetId}/manuals/instruction`, instructionManualFile.value);
  }
  if (serviceManualFile.value) {
    await api.upload(`/assets/${assetId}/manuals/service`, serviceManualFile.value);
  }
}

async function handleSubmit() {
  error.value = null;
  const payload = {
    name: form.name,
    brand: form.brand || null,
    model: form.model || null,
    description: form.description || null,
    category: form.category,
    status: form.status,
    location_id: form.location_id === "" ? null : Number(form.location_id),
    parent_id: form.parent_id === "" ? null : Number(form.parent_id),
    purchase_value: form.purchase_value === "" ? null : form.purchase_value,
    purchase_date: form.purchase_date || null,
    useful_life_months: form.useful_life_months === "" ? null : Number(form.useful_life_months),
    warranty_expiry_date: form.warranty_expiry_date || null,
    replacement_value: form.replacement_value === "" ? null : form.replacement_value,
    residual_value: form.residual_value === "" ? 0 : Number(form.residual_value),
    current_meter: form.current_meter === "" ? null : Number(form.current_meter),
    meter_unit: form.meter_unit || null,
  };
  try {
    let assetId = editingId.value;
    if (editingId.value) {
      await api.put(`/assets/${editingId.value}`, payload);
    } else {
      const created = await api.post("/assets", payload);
      assetId = created.id;
    }
    await uploadSelectedManuals(assetId);
    closeForm();
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function handleEdit(asset) {
  showForm.value = true;
  editingId.value = asset.id;
  form.name = asset.name;
  form.brand = asset.brand || "";
  form.model = asset.model || "";
  form.description = asset.description || "";
  form.category = asset.category || "appliance";
  form.status = asset.status || "active";
  form.location_id = asset.location_id != null ? String(asset.location_id) : "";
  form.parent_id = asset.parent_id != null ? String(asset.parent_id) : "";
  form.purchase_value = asset.purchase_value ?? "";
  form.purchase_date = asset.purchase_date || "";
  form.useful_life_months = asset.useful_life_months ?? "";
  form.warranty_expiry_date = asset.warranty_expiry_date || "";
  form.replacement_value = asset.replacement_value ?? "";
  form.residual_value = asset.residual_value ?? "0";
  form.current_meter = asset.current_meter ?? "";
  form.meter_unit = asset.meter_unit || "";
  instructionManualFile.value = null;
  serviceManualFile.value = null;
  meterFieldsManuallyShown.value = false;
  fileInputResetKey.value++;
}

async function handleDelete(id) {
  if (!confirm("Delete this asset and all its maintenance items?")) return;
  error.value = null;
  try {
    await api.del(`/assets/${id}`);
    load();
  } catch (err) {
    error.value = err.message;
  }
}

async function handleRemoveManual(manualType) {
  if (!editingId.value) return;
  error.value = null;
  try {
    await api.del(`/assets/${editingId.value}/manuals/${manualType}`);
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function onInstructionFileChange(event) {
  instructionManualFile.value = event.target.files[0] || null;
}

function onServiceFileChange(event) {
  serviceManualFile.value = event.target.files[0] || null;
}

function brandModel(a) {
  return [a.brand, a.model].filter(Boolean).join(" / ") || "—";
}

function purchaseInfo(a) {
  const parts = [];
  if (a.purchase_value != null) parts.push(Number(a.purchase_value).toFixed(2));
  if (a.purchase_date) parts.push(a.purchase_date);
  if (a.useful_life_months != null) parts.push(`${a.useful_life_months}mo`);
  return parts.join(" • ") || "—";
}

function meterInfo(a) {
  if (a.current_meter == null) return "—";
  return `${a.current_meter}${a.meter_unit ? " " + a.meter_unit : ""}`;
}

// Residual value is omitted when it's the common default (0) to avoid cluttering every
// row with "Residual 0.00" — it only shows up once someone actually sets it.
function capexInfo(a) {
  const parts = [];
  if (a.warranty_expiry_date) parts.push(`Warranty until ${a.warranty_expiry_date}`);
  if (a.replacement_value != null) parts.push(`Replacement ${Number(a.replacement_value).toFixed(2)}`);
  if (a.residual_value != null && Number(a.residual_value) !== 0) {
    parts.push(`Residual ${Number(a.residual_value).toFixed(2)}`);
  }
  return parts.join(" • ") || "—";
}

function locationName(a) {
  if (a.location_id == null) return "—";
  return locations.value.find((l) => l.id === a.location_id)?.name || "—";
}

function matchesSearch(a, query) {
  if (!query) return true;
  const haystack = [a.name, a.brand, a.model, locationName(a)]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return haystack.includes(query);
}

function compareAssets(a, b, key, direction) {
  const av = a[key];
  const bv = b[key];
  if (av == null && bv == null) return 0;
  if (av == null) return 1; // assets missing the sorted field always sort last
  if (bv == null) return -1;

  const cmp = typeof av === "string" ? av.localeCompare(bv) : av < bv ? -1 : av > bv ? 1 : 0;
  return direction === "asc" ? cmp : -cmp;
}

function toggleSortDirection() {
  sortDirection.value = sortDirection.value === "asc" ? "desc" : "asc";
}

const visibleAssets = computed(() => {
  const query = searchQuery.value.trim().toLowerCase();
  const filtered = assets.value.filter(
    (a) => (categoryFilter.value === "all" || a.category === categoryFilter.value) && matchesSearch(a, query)
  );
  return [...filtered].sort((a, b) => compareAssets(a, b, sortKey.value, sortDirection.value));
});

function categoryCount(category) {
  return category === "all"
    ? assets.value.length
    : assets.value.filter((a) => a.category === category).length;
}

// disposition "inline" opens the PDF in the browser's own viewer (new tab);
// "attachment" forces a save-as download instead.
function manualUrl(assetId, manualType, disposition = "inline") {
  return api.url(`/assets/${assetId}/manuals/${manualType}?disposition=${disposition}`);
}

// PLAN.md §4.3's two independent alert conditions are already evaluated server-side
// (Asset.replacement_alert) — this just maps the result to a label/badge class.
function alertLabel(alert) {
  return alert === "critical" ? "Critical" : "Warning";
}

function alertBadgeClass(alert) {
  return alert === "critical" ? "status-overdue" : "status-due_soon";
}

const STATUS_BADGE_CLASSES = {
  active: "status-ok",
  in_maintenance: "status-due_soon",
  retired: "status-unscheduled",
};

function statusBadgeClass(status) {
  return STATUS_BADGE_CLASSES[status] || "status-unscheduled";
}

function statusLabel(status) {
  return status === "in_maintenance" ? "In maintenance" : status === "retired" ? "Retired" : "Active";
}

function categoryLabel(category) {
  return (category || "").replace("_", " ");
}

function lifeUsedInfo(a) {
  return a.pct_life_used != null ? `${Number(a.pct_life_used).toFixed(0)}% life used` : null;
}

const activeAssets = computed(() => assets.value.filter((a) => a.status === "active"));

const activeRoomCount = computed(
  () => new Set(activeAssets.value.map((a) => a.location_id).filter((id) => id != null)).size
);

// Upcoming only (today through +90 days) — the mockup's caption is "within 90 days",
// and an already-expired warranty isn't "expiring soon".
const warrantiesExpiringSoonCount = computed(() => {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const cutoff = new Date(today);
  cutoff.setDate(cutoff.getDate() + 90);
  return activeAssets.value.filter((a) => {
    if (!a.warranty_expiry_date) return false;
    const expiry = new Date(`${a.warranty_expiry_date}T00:00:00`);
    return expiry >= today && expiry <= cutoff;
  }).length;
});

// Assets with no replacement_value are left out rather than counted as zero — the
// budget already flags those separately as "excluded for lack of an estimate".
const trackedHomeValue = computed(() =>
  activeAssets.value
    .filter((a) => a.replacement_value != null)
    .reduce((sum, a) => sum + Number(a.replacement_value), 0)
);
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <section class="page-header">
      <div>
        <h1>Home Assets</h1>
        <p class="muted">
          Everything keeping your home running, with warranties and manuals ready when you need them.
        </p>
      </div>
      <button type="button" class="primary" @click="openNewForm">+ Add asset</button>
    </section>

    <section class="stat-strip" aria-label="Asset summary">
      <article class="stat-card">
        <header>
          <span>Active assets</span>
          <span class="material-symbols-outlined" aria-hidden="true">inventory_2</span>
        </header>
        <div class="stat-value">{{ activeAssets.length }}</div>
        <p class="muted">across {{ activeRoomCount }} room(s)</p>
      </article>
      <article class="stat-card">
        <header>
          <span>Warranties expiring soon</span>
          <span class="material-symbols-outlined" aria-hidden="true">verified_user</span>
        </header>
        <div class="stat-value">{{ warrantiesExpiringSoonCount }}</div>
        <p class="muted">within 90 days</p>
      </article>
      <article class="stat-card">
        <header>
          <span>Tracked home value</span>
          <span class="material-symbols-outlined" aria-hidden="true">savings</span>
        </header>
        <div class="stat-value">{{ trackedHomeValue.toFixed(2) }}</div>
        <p class="muted">replacement est.</p>
      </article>
    </section>

    <div class="card">
      <h2>Assets</h2>
      <p v-if="assets.length === 0" class="muted">No assets yet.</p>
      <template v-else>
        <div class="list-toolbar">
          <div class="chip-group" role="group" aria-label="Category filters">
            <button
              type="button"
              class="filter-chip"
              :class="{ active: categoryFilter === 'all' }"
              :aria-pressed="categoryFilter === 'all'"
              @click="categoryFilter = 'all'"
            >
              All ({{ categoryCount("all") }})
            </button>
            <button
              v-for="c in CATEGORIES"
              :key="c"
              type="button"
              class="filter-chip"
              :class="{ active: categoryFilter === c }"
              :aria-pressed="categoryFilter === c"
              @click="categoryFilter = c"
            >
              {{ categoryLabel(c) }} ({{ categoryCount(c) }})
            </button>
          </div>

          <div class="list-toolbar-controls">
            <label class="search-field">
              <span class="sr-only">Search assets</span>
              <span class="material-symbols-outlined" aria-hidden="true">search</span>
              <input v-model="searchQuery" type="search" placeholder="Search by name, brand, or location..." />
            </label>
            <div class="sort-control">
              <label class="sr-only" for="asset-sort">Sort by</label>
              <select id="asset-sort" v-model="sortKey">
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

        <p v-if="visibleAssets.length === 0" class="muted">No assets match your filters.</p>
        <div v-else class="asset-grid">
          <article v-for="a in visibleAssets" :key="a.id" class="asset-card">
            <header class="asset-card-header">
              <div>
                <h3>{{ a.name }}</h3>
                <p class="muted">{{ locationName(a) }} · {{ categoryLabel(a.category) }}</p>
              </div>
              <span class="status-badge" :class="statusBadgeClass(a.status)">{{ statusLabel(a.status) }}</span>
            </header>

            <div class="asset-card-body">
              <p class="muted">{{ brandModel(a) }}</p>
              <p class="muted">{{ purchaseInfo(a) }}</p>
              <p class="muted">{{ capexInfo(a) }}</p>
              <p v-if="meterInfo(a) !== '—'" class="muted">{{ meterInfo(a) }}</p>
              <p v-if="lifeUsedInfo(a)" class="muted">{{ lifeUsedInfo(a) }}</p>
              <span
                v-if="a.replacement_alert"
                class="status-badge alert-badge"
                :class="alertBadgeClass(a.replacement_alert)"
              >
                {{ alertLabel(a.replacement_alert) }}
              </span>
            </div>

            <footer class="asset-card-footer">
              <div class="row-actions">
                <template v-if="a.instruction_manual_original_name">
                  <a :href="manualUrl(a.id, 'instruction')" target="_blank">Instructions</a>
                  <a :href="manualUrl(a.id, 'instruction', 'attachment')" title="Download instruction manual">⬇</a>
                </template>
                <template v-if="a.service_manual_original_name">
                  <a :href="manualUrl(a.id, 'service')" target="_blank">Service</a>
                  <a :href="manualUrl(a.id, 'service', 'attachment')" title="Download service manual">⬇</a>
                </template>
                <span
                  v-if="!a.instruction_manual_original_name && !a.service_manual_original_name"
                  class="muted"
                  >No manuals</span
                >
              </div>
              <div class="row-actions">
                <router-link :to="`/assets/${a.id}/almanac`">Almanac</router-link>
                <button @click="handleEdit(a)">Edit</button>
                <button class="danger" @click="handleDelete(a.id)">Delete</button>
              </div>
            </footer>
          </article>
        </div>
      </template>
    </div>

    <div v-if="showForm" class="form-drawer-overlay" @click="closeForm">
      <div class="form-drawer open" @click.stop>
        <div class="form-drawer-header">
          <h2>{{ editingId ? "Edit asset" : "New asset" }}</h2>
          <button type="button" class="form-drawer-close" aria-label="Close" @click="closeForm">
            ✕
          </button>
        </div>
        <div class="form-drawer-body">
          <form @submit.prevent="handleSubmit">
            <div class="form-grid">
              <div class="field">
                <label>Name *</label>
                <input v-model="form.name" required />
              </div>
              <div class="field">
                <label>Brand (optional)</label>
                <input v-model="form.brand" />
              </div>
              <div class="field">
                <label>Model (optional)</label>
                <input v-model="form.model" />
              </div>
            </div>
            <div class="form-grid" style="margin-bottom: 0.75rem">
              <div class="field">
                <label>Category</label>
                <select v-model="form.category">
                  <option v-for="c in CATEGORIES" :key="c" :value="c">{{ c }}</option>
                </select>
              </div>
              <div class="field">
                <label>Status</label>
                <select v-model="form.status">
                  <option v-for="s in STATUSES" :key="s" :value="s">{{ s }}</option>
                </select>
              </div>
              <div class="field">
                <label>Location (optional)</label>
                <select v-model="form.location_id">
                  <option value="">No location</option>
                  <option v-for="l in locations" :key="l.id" :value="String(l.id)">{{ l.name }}</option>
                </select>
              </div>
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Parent asset (optional)</label>
              <select v-model="form.parent_id">
                <option value="">No parent (top-level asset)</option>
                <option v-for="a in parentCandidates" :key="a.id" :value="String(a.id)">{{ a.name }}</option>
              </select>
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Description (optional)</label>
              <textarea
                v-model="form.description"
                placeholder="e.g. dimensions, compatible models, location"
              />
            </div>
            <div class="form-grid" style="margin-bottom: 0.75rem">
              <div class="field">
                <label>Purchase value (optional)</label>
                <input v-model="form.purchase_value" type="number" step="0.01" min="0" />
              </div>
              <div class="field">
                <label>Purchase date (optional)</label>
                <input v-model="form.purchase_date" type="date" />
              </div>
              <div class="field">
                <label>Useful life, in months (optional)</label>
                <input v-model="form.useful_life_months" type="number" step="1" min="0" />
              </div>
            </div>
            <div class="form-grid" style="margin-bottom: 0.75rem">
              <div class="field">
                <label>Warranty expiry (optional)</label>
                <input v-model="form.warranty_expiry_date" type="date" />
              </div>
              <div class="field">
                <label>Replacement value (optional)</label>
                <input v-model="form.replacement_value" type="number" step="0.01" min="0" />
              </div>
              <div class="field">
                <label>Residual value</label>
                <input v-model="form.residual_value" type="number" step="0.01" min="0" />
              </div>
            </div>
            <div v-if="showMeterFields" class="form-grid" style="margin-bottom: 0.75rem">
              <div class="field">
                <label>{{
                  form.category === "vehicle" ? "Odometer reading (optional)" : "Current meter reading (optional)"
                }}</label>
                <input v-model="form.current_meter" type="number" step="1" min="0" />
              </div>
              <div class="field">
                <label>{{
                  form.category === "vehicle" ? "Odometer unit (optional, e.g. km, mi)" : "Meter unit (optional)"
                }}</label>
                <input v-model="form.meter_unit" placeholder="e.g. km, hours" />
              </div>
            </div>
            <button
              v-else
              type="button"
              style="margin-bottom: 0.75rem"
              @click="meterFieldsManuallyShown = true"
            >
              + Track a meter reading
            </button>
            <div class="form-grid" style="margin-bottom: 0.75rem">
              <div class="field">
                <label>Instruction manual (optional, PDF)</label>
                <div v-if="editingAsset?.instruction_manual_original_name" class="row-actions">
                  <a :href="manualUrl(editingId, 'instruction')" target="_blank">
                    {{ editingAsset.instruction_manual_original_name }}
                  </a>
                  <a :href="manualUrl(editingId, 'instruction', 'attachment')">Download</a>
                  <button type="button" class="danger" @click="handleRemoveManual('instruction')">
                    Remove
                  </button>
                </div>
                <input
                  :key="`instruction-${fileInputResetKey}`"
                  type="file"
                  accept="application/pdf"
                  @change="onInstructionFileChange"
                />
              </div>
              <div class="field">
                <label>Service manual (optional, PDF)</label>
                <div v-if="editingAsset?.service_manual_original_name" class="row-actions">
                  <a :href="manualUrl(editingId, 'service')" target="_blank">
                    {{ editingAsset.service_manual_original_name }}
                  </a>
                  <a :href="manualUrl(editingId, 'service', 'attachment')">Download</a>
                  <button type="button" class="danger" @click="handleRemoveManual('service')">
                    Remove
                  </button>
                </div>
                <input
                  :key="`service-${fileInputResetKey}`"
                  type="file"
                  accept="application/pdf"
                  @change="onServiceFileChange"
                />
              </div>
            </div>
            <div class="form-actions">
              <button type="submit" class="primary">
                {{ editingId ? "Save changes" : "Add asset" }}
              </button>
              <button type="button" @click="closeForm">Cancel</button>
            </div>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>
