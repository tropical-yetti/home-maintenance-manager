<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { api } from "../api/client.js";

const assets = ref([]);
// Keyed by asset id — the two PLAN.md §6 names: replacement_value (inflation
// adjustment) and useful_life_months (extended life for a well-maintained asset).
const edits = reactive({});
const originals = reactive({});
const saveResults = reactive({}); // assetId -> "saved" | "error"

const error = ref(null);
const loading = ref(false);
const saving = ref(false);
const currentIndex = ref(0);

onMounted(load);

async function load() {
  loading.value = true;
  error.value = null;
  try {
    const data = await api.get("/assets");
    assets.value = data.filter((a) => a.status === "active");
    for (const asset of assets.value) {
      const draft = {
        replacement_value: asset.replacement_value ?? "",
        useful_life_months: asset.useful_life_months ?? "",
      };
      edits[asset.id] = { ...draft };
      originals[asset.id] = { ...draft };
    }
    currentIndex.value = 0;
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
}

function hasChanged(assetId) {
  const e = edits[assetId];
  const o = originals[assetId];
  return e.replacement_value !== o.replacement_value || e.useful_life_months !== o.useful_life_months;
}

const changedAssets = computed(() => assets.value.filter((a) => hasChanged(a.id)));
const currentAsset = computed(() => assets.value[currentIndex.value]);

function goPrev() {
  if (currentIndex.value > 0) currentIndex.value -= 1;
}

function goNext() {
  if (currentIndex.value < assets.value.length - 1) currentIndex.value += 1;
}

function alertLabel(alert) {
  return alert === "critical" ? "Critical" : "Warning";
}

function alertBadgeClass(alert) {
  return alert === "critical" ? "status-overdue" : "status-due_soon";
}

async function saveAll() {
  saving.value = true;
  error.value = null;
  // Sequential, not Promise.all — PLAN.md §6's own completion criterion for this
  // slice is "sem conflitos de gravação no SQLite"; one write at a time avoids
  // piling up concurrent writers against the same file for no benefit (the review
  // is a once-a-year action, not a latency-sensitive one).
  for (const asset of changedAssets.value) {
    const draft = edits[asset.id];
    try {
      // PUT /api/assets/{id} replaces the whole record (schemas.AssetUpdate), not a
      // partial patch — send every field back, not just the two being revised.
      // Pydantic ignores the extra computed/read-only fields (tco, created_at, etc.)
      // that ride along on the spread.
      await api.put(`/assets/${asset.id}`, {
        ...asset,
        replacement_value: draft.replacement_value === "" ? null : draft.replacement_value,
        useful_life_months: draft.useful_life_months === "" ? null : Number(draft.useful_life_months),
      });
      saveResults[asset.id] = "saved";
    } catch (err) {
      saveResults[asset.id] = "error";
    }
  }
  saving.value = false;
  await load();
}
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <section class="page-header">
      <div>
        <h1>Annual Review</h1>
        <p class="muted">
          A once-a-year check-in on every active asset's replacement value and useful life —
          the two figures the budget and replacement-alert math depend on.
        </p>
      </div>
      <button
        type="button"
        class="primary"
        :disabled="changedAssets.length === 0 || saving"
        @click="saveAll"
      >
        {{ saving ? "Saving…" : `Save changes (${changedAssets.length})` }}
      </button>
    </section>

    <div class="card">
      <p v-if="!loading && assets.length === 0" class="muted">
        No active assets registered yet.
      </p>

      <template v-else>
        <div class="table-scroll review-table">
          <table>
            <thead>
              <tr>
                <th>Asset</th>
                <th>Category</th>
                <th>Life used</th>
                <th>Alert</th>
                <th>Replacement value</th>
                <th>Useful life (months)</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="asset in assets" :key="asset.id">
                <td>{{ asset.name }}</td>
                <td class="muted">{{ asset.category }}</td>
                <td class="muted">
                  <template v-if="asset.pct_life_used != null">
                    {{ Number(asset.pct_life_used).toFixed(0) }}%
                  </template>
                  <template v-else>—</template>
                </td>
                <td>
                  <span
                    v-if="asset.replacement_alert"
                    class="status-badge"
                    :class="alertBadgeClass(asset.replacement_alert)"
                  >
                    {{ alertLabel(asset.replacement_alert) }}
                  </span>
                  <span v-else class="muted">—</span>
                </td>
                <td>
                  <input
                    v-model="edits[asset.id].replacement_value"
                    type="number"
                    step="0.01"
                    inputmode="decimal"
                  />
                </td>
                <td>
                  <input
                    v-model="edits[asset.id].useful_life_months"
                    type="number"
                    step="1"
                    inputmode="numeric"
                  />
                </td>
                <td>
                  <span v-if="saveResults[asset.id] === 'saved'" class="muted">Saved</span>
                  <span v-else-if="saveResults[asset.id] === 'error'" class="error-banner">Error</span>
                  <span v-else-if="hasChanged(asset.id)" class="muted">Edited</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="review-cards" v-if="currentAsset">
          <div class="list-header">
            <span class="muted">{{ currentIndex + 1 }} / {{ assets.length }}</span>
            <div class="row-actions">
              <button type="button" :disabled="currentIndex === 0" @click="goPrev">Previous</button>
              <button type="button" :disabled="currentIndex === assets.length - 1" @click="goNext">
                Next
              </button>
            </div>
          </div>

          <div class="timeline-entry">
            <div class="timeline-entry-header">
              <strong>{{ currentAsset.name }}</strong>
              <span class="muted">{{ currentAsset.category }}</span>
            </div>
            <p class="muted">
              <template v-if="currentAsset.pct_life_used != null">
                Life used: {{ Number(currentAsset.pct_life_used).toFixed(0) }}%
              </template>
              <span
                v-if="currentAsset.replacement_alert"
                class="status-badge"
                :class="alertBadgeClass(currentAsset.replacement_alert)"
              >
                {{ alertLabel(currentAsset.replacement_alert) }}
              </span>
            </p>
            <div class="form-grid">
              <label class="field">
                Replacement value
                <input
                  v-model="edits[currentAsset.id].replacement_value"
                  type="number"
                  step="0.01"
                  inputmode="decimal"
                />
              </label>
              <label class="field">
                Useful life (months)
                <input
                  v-model="edits[currentAsset.id].useful_life_months"
                  type="number"
                  step="1"
                  inputmode="numeric"
                />
              </label>
            </div>
            <span v-if="saveResults[currentAsset.id] === 'saved'" class="muted">Saved</span>
            <span v-else-if="saveResults[currentAsset.id] === 'error'" class="error-banner">Error</span>
            <span v-else-if="hasChanged(currentAsset.id)" class="muted">Edited</span>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>
