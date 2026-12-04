<script setup>
import { computed, onMounted, ref } from "vue";
import { api } from "../api/client.js";

const MONTH_ABBR = [
  "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
];

function formatMoney(value) {
  return Number(value).toFixed(2);
}

function monthLabel(monthStr) {
  const [year, month] = monthStr.split("-").map(Number);
  return `${MONTH_ABBR[month - 1]} ${year}`;
}

const summary = ref(null);
const forecast = ref([]);
const error = ref(null);
const showForecastTable = ref(false);

onMounted(async () => {
  try {
    const [summaryData, forecastData] = await Promise.all([
      api.get("/budget/summary"),
      api.get("/budget/forecast?months=12"),
    ]);
    summary.value = summaryData;
    forecast.value = forecastData;
  } catch (err) {
    error.value = err.message;
  }
});

// PLAN.md §4.2.A's split: Fundo de Reposição (replacement reserve) vs. Fundo de
// Manutenção (preventive budget + corrective buffer combined).
const maintenanceFund = computed(() => {
  if (!summary.value) return 0;
  return Number(summary.value.opex_prev) + Number(summary.value.buffer_opex);
});

const hasUnestimatedItems = computed(() => {
  if (!summary.value) return false;
  return summary.value.assets_without_estimate.length > 0 || summary.value.plans_without_estimate.length > 0;
});

const maxForecastTotal = computed(() => Math.max(0, ...forecast.value.map((m) => Number(m.total))));

function barHeightPct(month) {
  if (maxForecastTotal.value === 0) return 0;
  return (Number(month.total) / maxForecastTotal.value) * 100;
}

function isMaxMonth(month) {
  return maxForecastTotal.value > 0 && Number(month.total) === maxForecastTotal.value;
}

function barAriaLabel(month) {
  const due = month.due.length === 0
    ? "nothing due"
    : month.due.map((d) => `${d.asset_name} (${d.plan_name})`).join(", ");
  return `${monthLabel(month.month)}: ${formatMoney(month.total)} — ${due}`;
}

const hasAnyForecastTotal = computed(() => forecast.value.some((m) => Number(m.total) > 0));
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <template v-if="summary">
      <div
        v-if="hasUnestimatedItems"
        class="warning-banner"
      >
        <strong>Some items are excluded from these numbers for lack of data</strong>
        <div v-if="summary.assets_without_estimate.length > 0">
          Assets without a replacement estimate: {{ summary.assets_without_estimate.join(", ") }}
        </div>
        <div v-if="summary.plans_without_estimate.length > 0">
          Plans without a cost estimate: {{ summary.plans_without_estimate.join(", ") }}
        </div>
      </div>

      <div class="card">
        <h2>Recommended monthly contribution</h2>
        <div class="stat-grid">
          <div class="stat-tile hero">
            <div class="stat-label">Total</div>
            <div class="stat-value">{{ formatMoney(summary.total) }}</div>
          </div>
          <div class="stat-tile">
            <div class="stat-label">Replacement fund (CAPEX)</div>
            <div class="stat-value">{{ formatMoney(summary.capex_mensal) }}</div>
          </div>
          <div class="stat-tile">
            <div class="stat-label">Maintenance fund (OPEX + buffer)</div>
            <div class="stat-value">{{ formatMoney(maintenanceFund) }}</div>
            <div class="stat-sub">
              Preventive {{ formatMoney(summary.opex_prev) }} + corrective buffer
              {{ formatMoney(summary.buffer_opex) }}
            </div>
          </div>
        </div>

        <p v-if="summary.by_category.length === 0" class="muted">
          No active assets or plans registered yet.
        </p>
        <div v-else class="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Category</th>
                <th>CAPEX</th>
                <th>OPEX</th>
                <th>Buffer</th>
                <th>Total</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="c in summary.by_category" :key="c.category">
                <td>{{ c.category }}</td>
                <td>{{ formatMoney(c.capex_mensal) }}</td>
                <td>{{ formatMoney(c.opex_prev) }}</td>
                <td>{{ formatMoney(c.buffer_opex) }}</td>
                <td>{{ formatMoney(c.total) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <h2>Projected disbursements (next 12 months)</h2>
        <p v-if="!hasAnyForecastTotal" class="muted">
          No upcoming maintenance plans with a recurring schedule yet.
        </p>
        <template v-else>
          <div class="budget-chart-bars">
            <div v-for="month in forecast" :key="month.month" class="budget-chart-bar-col">
              <div
                class="budget-chart-bar"
                tabindex="0"
                :aria-label="barAriaLabel(month)"
              >
                <div class="budget-chart-bar-fill" :style="{ height: barHeightPct(month) + '%' }">
                  <span v-if="isMaxMonth(month)" class="budget-chart-bar-value">
                    {{ formatMoney(month.total) }}
                  </span>
                  <div class="budget-chart-tooltip">
                    <strong>{{ formatMoney(month.total) }}</strong>
                    <div v-if="month.due.length === 0" class="muted">Nothing due</div>
                    <ul v-else>
                      <li v-for="d in month.due" :key="d.maintenance_plan_id">
                        {{ d.asset_name }} — {{ d.plan_name }}
                      </li>
                    </ul>
                  </div>
                </div>
              </div>
              <span class="budget-chart-bar-label">{{ monthLabel(month.month) }}</span>
            </div>
          </div>

          <button type="button" class="link-button" @click="showForecastTable = !showForecastTable">
            {{ showForecastTable ? "Hide" : "Show" }} as table
          </button>

          <div v-if="showForecastTable" class="table-scroll" style="margin-top: 0.75rem">
            <table>
              <thead>
                <tr>
                  <th>Month</th>
                  <th>Total</th>
                  <th>Due</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="month in forecast" :key="month.month">
                  <td>{{ monthLabel(month.month) }}</td>
                  <td>{{ formatMoney(month.total) }}</td>
                  <td class="muted">
                    <template v-if="month.due.length === 0">—</template>
                    <template v-else>
                      {{ month.due.map((d) => `${d.asset_name} (${d.plan_name})`).join(", ") }}
                    </template>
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
