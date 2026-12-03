<script setup>
import { computed, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api } from "../api/client.js";

const route = useRoute();

const asset = ref(null);
const assets = ref([]);
const workOrders = ref([]);
const maintenancePlans = ref([]);
const providers = ref([]);
const error = ref(null);

function load() {
  error.value = null;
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

const timeline = computed(() =>
  asset.value
    ? workOrders.value
        .filter((w) => w.asset_id === asset.value.id)
        .slice()
        .sort((a, b) => b.performed_at.localeCompare(a.performed_at))
    : []
);

function planName(id) {
  if (!id) return "—";
  return maintenancePlans.value.find((p) => p.id === id)?.name || "—";
}

function providerName(id) {
  if (!id) return "—";
  return providers.value.find((p) => p.id === id)?.name || "—";
}

// disposition "inline" opens the file in the browser's own viewer (new tab);
// "attachment" forces a save-as download instead.
function manualUrl(assetId, manualType, disposition = "inline") {
  return api.url(`/assets/${assetId}/manuals/${manualType}?disposition=${disposition}`);
}

function receiptUrl(workOrderId, disposition = "inline") {
  return api.url(`/work-orders/${workOrderId}/receipt?disposition=${disposition}`);
}
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <p><router-link to="/assets">&larr; Back to assets</router-link></p>

    <template v-if="asset">
      <div class="card">
        <h2>{{ asset.name }}</h2>
        <p class="muted">
          {{ asset.category }} • {{ asset.status }}
          <template v-if="parent">
            • Part of
            <router-link :to="`/assets/${parent.id}/almanac`">{{ parent.name }}</router-link>
          </template>
        </p>
        <p v-if="asset.brand || asset.model" class="muted">
          {{ [asset.brand, asset.model].filter(Boolean).join(" / ") }}
        </p>
        <p v-if="asset.description">{{ asset.description }}</p>
      </div>

      <div class="card">
        <h2>Attachments</h2>
        <div
          v-if="!asset.instruction_manual_original_name && !asset.service_manual_original_name"
          class="muted"
        >
          No manuals uploaded for this asset.
        </div>
        <div v-else class="row-actions">
          <template v-if="asset.instruction_manual_original_name">
            <a :href="manualUrl(asset.id, 'instruction')" target="_blank">
              {{ asset.instruction_manual_original_name }}
            </a>
            <a :href="manualUrl(asset.id, 'instruction', 'attachment')" title="Download">⬇</a>
          </template>
          <template v-if="asset.service_manual_original_name">
            <a :href="manualUrl(asset.id, 'service')" target="_blank">
              {{ asset.service_manual_original_name }}
            </a>
            <a :href="manualUrl(asset.id, 'service', 'attachment')" title="Download">⬇</a>
          </template>
        </div>
      </div>

      <div class="card">
        <h2>Sub-assets</h2>
        <p v-if="children.length === 0" class="muted">No sub-assets registered.</p>
        <ul v-else class="plain-list">
          <li v-for="child in children" :key="child.id">
            <router-link :to="`/assets/${child.id}/almanac`">{{ child.name }}</router-link>
            <span class="muted"> — {{ child.category }} • {{ child.status }}</span>
          </li>
        </ul>
      </div>

      <div class="card">
        <h2>Timeline</h2>
        <p v-if="timeline.length === 0" class="muted">No work orders logged yet.</p>
        <template v-else>
          <div class="timeline-cards">
            <div v-for="wo in timeline" :key="wo.id" class="timeline-entry">
              <div class="timeline-entry-header">
                <strong>{{ wo.performed_at }}</strong>
                <span class="muted">{{ wo.work_type }}</span>
              </div>
              <p>{{ wo.description }}</p>
              <p class="muted">
                Plan: {{ planName(wo.maintenance_plan_id) }} • Provider:
                {{ providerName(wo.provider_id) }} • Cost: {{ Number(wo.cost).toFixed(2) }}
                <template v-if="wo.meter_at_execution != null"> • Meter: {{ wo.meter_at_execution }}</template>
              </p>
              <p v-if="wo.receipt_original_name">
                <a :href="receiptUrl(wo.id)" target="_blank">{{ wo.receipt_original_name }}</a>
              </p>
            </div>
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
                <tr v-for="wo in timeline" :key="wo.id">
                  <td>{{ wo.performed_at }}</td>
                  <td class="muted">{{ wo.work_type }}</td>
                  <td>{{ wo.description }}</td>
                  <td class="muted">{{ planName(wo.maintenance_plan_id) }}</td>
                  <td class="muted">{{ providerName(wo.provider_id) }}</td>
                  <td class="muted">{{ Number(wo.cost).toFixed(2) }}</td>
                  <td class="muted">{{ wo.meter_at_execution ?? "—" }}</td>
                  <td>
                    <a v-if="wo.receipt_original_name" :href="receiptUrl(wo.id)" target="_blank">
                      {{ wo.receipt_original_name }}
                    </a>
                    <span v-else class="muted">—</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </div>
    </template>
  </div>
</template>
