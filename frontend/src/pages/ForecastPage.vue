<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { api } from "../api/client.js";
import SortableHeader from "../components/SortableHeader.vue";
import { useForecast } from "../composables/useForecast.js";

const STATUS_LABELS = {
  overdue: "Overdue",
  due_soon: "Due soon",
  ok: "OK",
  unscheduled: "Unscheduled",
};

const NEAR_STATUSES = new Set(["overdue", "due_soon"]);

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
const sortKey = ref(null);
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

function handleSort(key) {
  if (sortKey.value === key) {
    sortDirection.value = sortDirection.value === "asc" ? "desc" : "asc";
  } else {
    sortKey.value = key;
    sortDirection.value = "asc";
  }
}

const sortedForecast = computed(() => {
  if (!sortKey.value) return forecast.value;
  return [...forecast.value].sort((a, b) =>
    compareForSort(a, b, sortKey.value, sortDirection.value)
  );
});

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
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <div
      v-if="overdueCount > 0 || dueSoonCount > 0 || missingSupplyCount > 0"
      class="card"
      :style="{ borderColor: overdueCount > 0 ? '#dc2626' : '#d97706' }"
    >
      <h2>Notifications</h2>
      <p>
        <template v-if="overdueCount > 0"
          ><strong>{{ overdueCount }}</strong> maintenance item(s) overdue.
        </template>
        <template v-if="dueSoonCount > 0"
          ><strong>{{ dueSoonCount }}</strong> maintenance item(s) due within 30 days.
        </template>
        <template v-if="missingSupplyCount > 0"
          ><strong>{{ missingSupplyCount }}</strong> maintenance item(s) with a low-stock
          supply.</template
        >
      </p>
    </div>

    <div class="card">
      <h2>Maintenance forecast</h2>
      <p v-if="forecast.length === 0" class="muted">No maintenance items registered yet.</p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr>
              <SortableHeader
                field-key="asset_name"
                label="Asset"
                :sort-key="sortKey"
                :sort-direction="sortDirection"
                @sort="handleSort"
              />
              <th>Maintenance item</th>
              <th>Interval</th>
              <SortableHeader
                field-key="last_performed_at"
                label="Last performed"
                :sort-key="sortKey"
                :sort-direction="sortDirection"
                @sort="handleSort"
              />
              <SortableHeader
                field-key="next_due_at"
                label="Next due"
                :sort-key="sortKey"
                :sort-direction="sortDirection"
                @sort="handleSort"
              />
              <th>Status</th>
              <th>Supplies</th>
              <th>Log completion</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="f in sortedForecast" :key="f.id">
              <td>{{ f.asset_name }}</td>
              <td>
                <span
                  v-if="NEAR_STATUSES.has(f.status)"
                  class="near-dot"
                  title="Needs maintenance soon"
                />
                {{ f.name }}
              </td>
              <td>
                <template v-if="f.interval_months != null">{{ f.interval_months }} mo</template>
                <template v-if="f.interval_months != null && f.interval_meter != null"> / </template>
                <template v-if="f.interval_meter != null">{{ f.interval_meter }} meter</template>
              </td>
              <td class="muted">{{ f.last_performed_at || "never" }}</td>
              <td class="muted">
                {{ f.next_due_at || "—" }}
                <template v-if="f.next_due_meter != null">({{ f.next_due_meter }})</template>
              </td>
              <td>
                <span :class="`status-badge status-${f.status}`">{{
                  STATUS_LABELS[f.status]
                }}</span>
              </td>
              <td class="muted">
                <span v-if="f.missing_supplies?.length > 0" title="Low on stock">
                  ⚠ {{ missingSupplyLabel(f) }}
                </span>
                <template v-else>—</template>
              </td>
              <td>
                <div class="row-actions">
                  <input
                    type="date"
                    :value="dateFor(f.id)"
                    @input="handleDateChange(f.id, $event)"
                  />
                  <button class="primary" @click="handleLogCompletion(f)">Log</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
