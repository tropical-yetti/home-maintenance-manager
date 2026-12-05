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
const assets = ref([]);
const error = ref(null);
const showForecastTable = ref(false);

onMounted(async () => {
  try {
    const [summaryData, forecastData, assetsData] = await Promise.all([
      api.get("/budget/summary"),
      api.get("/budget/forecast?months=12"),
      api.get("/assets"),
    ]);
    summary.value = summaryData;
    forecast.value = forecastData;
    assets.value = assetsData;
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

// The DS mockup's CAPEX card captions the figure with "across N assets" — not a
// field `/budget/summary` returns, so it's derived the same way the backend itself
// defines "excluded for lack of an estimate": active assets minus the named ones in
// `assets_without_estimate`.
const capexAssetCount = computed(() => {
  if (!summary.value) return 0;
  const activeCount = assets.value.filter((a) => a.status === "active").length;
  return Math.max(0, activeCount - summary.value.assets_without_estimate.length);
});

const totalForecast = computed(() => forecast.value.reduce((sum, m) => sum + Number(m.total), 0));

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

    <section class="page-header">
      <div>
        <h1>Home Budget</h1>
        <p class="muted">
          Monthly reserve targets and 12-month projected upkeep based on your assets and plans.
        </p>
      </div>
    </section>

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

      <section class="stat-strip" aria-label="Recommended monthly contribution">
        <article class="stat-card">
          <header>
            <span>Total monthly reserve</span>
            <span class="material-symbols-outlined" aria-hidden="true">account_balance_wallet</span>
          </header>
          <div class="stat-value">{{ formatMoney(summary.total) }}</div>
          <p class="muted">/ month</p>
        </article>
        <article class="stat-card">
          <header>
            <span>Replacement fund (CAPEX)</span>
            <span class="material-symbols-outlined" aria-hidden="true">savings</span>
          </header>
          <div class="stat-value">{{ formatMoney(summary.capex_mensal) }}</div>
          <p class="muted">across {{ capexAssetCount }} asset(s)</p>
        </article>
        <article class="stat-card">
          <header>
            <span>Maintenance fund (OPEX + buffer)</span>
            <span class="material-symbols-outlined" aria-hidden="true">tune</span>
          </header>
          <div class="stat-value">{{ formatMoney(maintenanceFund) }}</div>
          <p class="muted">
            Preventive {{ formatMoney(summary.opex_prev) }} + corrective buffer
            {{ formatMoney(summary.buffer_opex) }}
          </p>
        </article>
      </section>

      <div class="card">
        <h2>By category</h2>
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
        <div class="list-header">
          <h2>Projected disbursements (next 12 months)</h2>
          <span v-if="hasAnyForecastTotal" class="muted">{{ formatMoney(totalForecast) }} est. total</span>
        </div>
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
