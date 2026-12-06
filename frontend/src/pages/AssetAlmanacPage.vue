<script setup>
import { computed, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api } from "../api/client.js";
import {
  categoryLabel,
  isWarrantyExpiringSoon,
  statusBadgeClass,
  statusLabel,
} from "../utils/assetDisplay.js";
import { workTypeBadgeClass, workTypeLabel } from "../utils/workOrderDisplay.js";

const TYPE_FILTER_OPTIONS = [
  { key: "preventive", label: "Preventive" },
  { key: "corrective", label: "Corrective" },
  { key: "upgrade", label: "Upgrade" },
];

const route = useRoute();

const asset = ref(null);
const assets = ref([]);
const locations = ref([]);
const workOrders = ref([]);
const maintenancePlans = ref([]);
const providers = ref([]);
const error = ref(null);
const typeFilter = ref("all");

function load() {
  error.value = null;
  typeFilter.value = "all";
  const id = Number(route.params.id);
  api
    .get(`/assets/${id}`)
    .then((data) => {
      asset.value = data;
    })
    .catch((e) => {
      error.value = e.message;
    });
  api.get("/assets").then((data) => (assets.value = data));
  api.get("/locations").then((data) => (locations.value = data));
  api.get("/work-orders").then((data) => (workOrders.value = data));
  api.get("/maintenance-plans").then((data) => (maintenancePlans.value = data));
  api.get("/service-providers").then((data) => (providers.value = data));
}

onMounted(load);
// Navigating from one almanac to a sub-asset's almanac reuses this same component
// instance (same route, different param) — Vue Router won't remount it, so a watcher
// is needed to reload for the new id.
watch(() => route.params.id, load);

const parent = computed(() =>
  asset.value?.parent_id != null ? assets.value.find((a) => a.id === asset.value.parent_id) : null
);

const children = computed(() =>
  asset.value ? assets.value.filter((a) => a.parent_id === asset.value.id) : []
);

function locationName(locationId) {
  if (locationId == null) return null;
  return locations.value.find((l) => l.id === locationId)?.name || null;
}

const brandModel = computed(() =>
  asset.value ? [asset.value.brand, asset.value.model].filter(Boolean).join(" / ") : ""
);

const warrantyExpiringSoon = computed(
  () => asset.value?.status === "active" && isWarrantyExpiringSoon(asset.value.warranty_expiry_date)
);

const timeline = computed(() =>
  asset.value
    ? workOrders.value
        .filter((w) => w.asset_id === asset.value.id)
        .slice()
        .sort((a, b) => b.performed_at.localeCompare(a.performed_at))
    : []
);

const visibleTimeline = computed(() =>
  typeFilter.value === "all" ? timeline.value : timeline.value.filter((w) => w.work_type === typeFilter.value)
);

function typeCount(filter) {
  return filter === "all" ? timeline.value.length : timeline.value.filter((w) => w.work_type === filter).length;
}

// Real spend logged against this asset, distinct from TCO (which also counts the
// purchase price) — the mockup's "Total spent to date".
const totalSpent = computed(() => timeline.value.reduce((sum, w) => sum + Number(w.cost || 0), 0));

function planName(id) {
  if (!id) return null;
  return maintenancePlans.value.find((p) => p.id === id)?.name || null;
}

function providerName(id) {
  if (!id) return null;
  return providers.value.find((p) => p.id === id)?.name || null;
}

function whoAndWhy(wo) {
  return [providerName(wo.provider_id), planName(wo.maintenance_plan_id)].filter(Boolean).join(" · ");
}

function costAndMeter(wo) {
  const parts = [Number(wo.cost).toFixed(2)];
  if (wo.meter_at_execution != null) parts.push(`Meter ${wo.meter_at_execution}`);
  return parts.join(" · ");
}

const manuals = computed(() => {
  if (!asset.value) return [];
  const list = [];
  if (asset.value.instruction_manual_original_name) {
    list.push({ type: "instruction", label: "Instruction manual", name: asset.value.instruction_manual_original_name });
  }
  if (asset.value.service_manual_original_name) {
    list.push({ type: "service", label: "Service manual", name: asset.value.service_manual_original_name });
  }
  return list;
});

// disposition "inline" opens the file in the browser's own viewer (new tab);
// "attachment" forces a save-as download instead.
function manualUrl(assetId, manualType, disposition = "inline") {
  return api.url(`/assets/${assetId}/manuals/${manualType}?disposition=${disposition}`);
}

function receiptUrl(workOrderId, disposition = "inline") {
  return api.url(`/work-orders/${workOrderId}/receipt?disposition=${disposition}`);
}

// PLAN.md §4.3's two independent alert conditions are already evaluated server-side
// (Asset.replacement_alert) — this just maps the result to a label/badge class.
function alertLabel(alert) {
  return alert === "critical" ? "Critical: consider replacement" : "Replacement advised";
}

function alertBadgeClass(alert) {
  return alert === "critical" ? "status-overdue" : "status-due_soon";
}
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <p>
      <router-link to="/assets" class="pill-link">
        <span class="material-symbols-outlined" aria-hidden="true">arrow_back</span>
        Back to assets
      </router-link>
    </p>

    <template v-if="asset">
      <section class="card almanac-hero" aria-label="Asset overview">
        <div class="page-header">
          <div>
            <div class="badge-row">
              <span class="badge-neutral">{{ categoryLabel(asset.category) }}</span>
              <span class="status-badge" :class="statusBadgeClass(asset.status)">
                {{ statusLabel(asset.status) }}
              </span>
              <span v-if="warrantyExpiringSoon" class="status-badge status-due_soon">
                Warranty expiring soon
              </span>
              <span
                v-if="asset.replacement_alert"
                class="status-badge alert-badge"
                :class="alertBadgeClass(asset.replacement_alert)"
              >
                {{ alertLabel(asset.replacement_alert) }}
              </span>
            </div>
            <h1>{{ asset.name }}</h1>
            <p v-if="asset.description" class="muted">{{ asset.description }}</p>
          </div>
          <div class="row-actions">
            <router-link class="button-link" :to="`/assets?edit=${asset.id}`">Edit asset</router-link>
            <router-link class="button-link primary" :to="`/work-orders?asset=${asset.id}`">
              + Log work order
            </router-link>
          </div>
        </div>

        <dl class="attribute-strip">
          <div>
            <dt>Brand &amp; model</dt>
            <dd>{{ brandModel || "—" }}</dd>
          </div>
          <div>
            <dt>Location</dt>
            <dd>{{ locationName(asset.location_id) || "—" }}</dd>
          </div>
          <div v-if="parent">
            <dt>Part of</dt>
            <dd>
              <router-link :to="`/assets/${parent.id}/almanac`">{{ parent.name }}</router-link>
            </dd>
          </div>
          <div>
            <dt>Warranty coverage</dt>
            <dd>{{ asset.warranty_expiry_date ? `Until ${asset.warranty_expiry_date}` : "—" }}</dd>
          </div>
          <div>
            <dt>Total spent to date</dt>
            <dd>{{ totalSpent.toFixed(2) }}</dd>
          </div>
          <div v-if="asset.tco != null">
            <dt>TCO</dt>
            <dd>{{ Number(asset.tco).toFixed(2) }}</dd>
          </div>
          <div v-if="asset.pct_life_used != null">
            <dt>Life used</dt>
            <dd>{{ Number(asset.pct_life_used).toFixed(0) }}%</dd>
          </div>
          <div v-if="asset.fatigue_index != null">
            <dt>Fatigue index</dt>
            <dd>{{ Number(asset.fatigue_index).toFixed(2) }}</dd>
          </div>
        </dl>
      </section>

      <div class="almanac-split">
        <section class="card" aria-label="Attachments">
          <div class="list-header">
            <div class="section-title">
              <span class="material-symbols-outlined" aria-hidden="true">description</span>
              <h2>Attachments</h2>
            </div>
          </div>
          <p v-if="manuals.length === 0" class="muted">No manuals uploaded for this asset.</p>
          <ul v-else class="location-list">
            <li v-for="m in manuals" :key="m.type" class="location-list-item">
              <span class="attachment-name">
                <span class="material-symbols-outlined" aria-hidden="true">picture_as_pdf</span>
                <span>
                  {{ m.name }}
                  <span class="muted attachment-kind">{{ m.label }}</span>
                </span>
              </span>
              <span class="row-actions">
                <a :href="manualUrl(asset.id, m.type)" target="_blank" class="pill-link">
                  <span class="material-symbols-outlined" aria-hidden="true">visibility</span>
                  View
                </a>
                <a
                  :href="manualUrl(asset.id, m.type, 'attachment')"
                  class="pill-link"
                  :aria-label="`Download ${m.name}`"
                  :title="`Download ${m.name}`"
                >
                  <span class="material-symbols-outlined" aria-hidden="true">download</span>
                </a>
              </span>
            </li>
          </ul>
        </section>

        <section class="card" aria-label="Sub-assets">
          <div class="list-header">
            <div class="section-title">
              <span class="material-symbols-outlined" aria-hidden="true">account_tree</span>
              <h2>Sub-assets</h2>
            </div>
          </div>
          <p v-if="children.length === 0" class="muted">No sub-assets registered.</p>
          <ul v-else class="location-list">
            <li v-for="child in children" :key="child.id" class="location-list-item">
              <span>
                <router-link :to="`/assets/${child.id}/almanac`">{{ child.name }}</router-link>
                <span class="muted attachment-kind">
                  {{ [locationName(child.location_id), categoryLabel(child.category)].filter(Boolean).join(" · ") }}
                </span>
              </span>
              <span class="status-badge" :class="statusBadgeClass(child.status)">
                {{ statusLabel(child.status) }}
              </span>
            </li>
          </ul>
        </section>
      </div>

      <section class="card" aria-label="Maintenance timeline">
        <div class="list-header">
          <div class="section-title">
            <span class="material-symbols-outlined" aria-hidden="true">history</span>
            <h2>Timeline</h2>
          </div>
          <div v-if="timeline.length > 0" class="chip-group" role="group" aria-label="Filter timeline">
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
        </div>

        <p v-if="timeline.length === 0" class="muted">No work orders logged yet.</p>
        <p v-else-if="visibleTimeline.length === 0" class="muted">No work orders of this type.</p>
        <template v-else>
          <div class="timeline-cards">
            <article v-for="wo in visibleTimeline" :key="wo.id" class="timeline-entry">
              <div class="timeline-entry-header">
                <span class="muted">{{ wo.performed_at }}</span>
                <span :class="workTypeBadgeClass(wo.work_type)">{{ workTypeLabel(wo.work_type) }}</span>
              </div>
              <p>{{ wo.description }}</p>
              <p v-if="whoAndWhy(wo)" class="muted">{{ whoAndWhy(wo) }}</p>
              <div class="timeline-entry-footer">
                <span>{{ costAndMeter(wo) }}</span>
                <a v-if="wo.receipt_original_name" :href="receiptUrl(wo.id)" target="_blank" class="wo-receipt-flag">
                  <span class="material-symbols-outlined" aria-hidden="true">receipt_long</span>
                  Receipt
                </a>
              </div>
            </article>
          </div>

          <div class="table-scroll timeline-table">
            <table>
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Type</th>
                  <th>Description</th>
                  <th>Plan</th>
                  <th>Provider</th>
                  <th>Cost</th>
                  <th>Meter</th>
                  <th>Receipt</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="wo in visibleTimeline" :key="wo.id">
                  <td>{{ wo.performed_at }}</td>
                  <td><span :class="workTypeBadgeClass(wo.work_type)">{{ workTypeLabel(wo.work_type) }}</span></td>
                  <td>{{ wo.description }}</td>
                  <td class="muted">{{ planName(wo.maintenance_plan_id) || "—" }}</td>
                  <td class="muted">{{ providerName(wo.provider_id) || "—" }}</td>
                  <td>{{ Number(wo.cost).toFixed(2) }}</td>
                  <td class="muted">{{ wo.meter_at_execution ?? "—" }}</td>
                  <td>
                    <a
                      v-if="wo.receipt_original_name"
                      :href="receiptUrl(wo.id)"
                      target="_blank"
                      class="wo-receipt-flag"
                      :title="wo.receipt_original_name"
                      :aria-label="`Receipt: ${wo.receipt_original_name}`"
                    >
                      <span class="material-symbols-outlined" aria-hidden="true">receipt_long</span>
                      PDF
                    </a>
                    <span v-else class="muted">—</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </section>
    </template>
  </div>
</template>
