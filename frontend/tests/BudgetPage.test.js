import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/api/client.js", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn(), upload: vi.fn(), url: vi.fn() },
}));

import { api } from "../src/api/client.js";
import BudgetPage from "../src/pages/BudgetPage.vue";

function sampleSummary(overrides = {}) {
  return {
    capex_mensal: "100.00",
    opex_prev: "40.00",
    buffer_opex: "10.00",
    total: "150.00",
    by_category: [
      { category: "appliance", capex_mensal: "100.00", opex_prev: "40.00", buffer_opex: "10.00", total: "150.00" },
    ],
    assets_without_estimate: [],
    plans_without_estimate: [],
    ...overrides,
  };
}

function sampleForecastMonth(overrides = {}) {
  return {
    month: "2026-12",
    total: "0.00",
    due: [],
    ...overrides,
  };
}

async function mountPage({ summary = sampleSummary(), forecast = [], assets = [] } = {}) {
  api.get.mockImplementation((path) => {
    if (path === "/budget/summary") return Promise.resolve(summary);
    if (path === "/budget/forecast?months=12") return Promise.resolve(forecast);
    if (path === "/assets") return Promise.resolve(assets);
    return Promise.resolve([]);
  });
  const wrapper = mount(BudgetPage);
  await flushPromises();
  return wrapper;
}

function statValue(wrapper, label) {
  return wrapper.findAll(".stat-card").find((c) => c.text().includes(label)).find(".stat-value").text();
}

describe("BudgetPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows the recommended monthly contribution split into replacement and maintenance funds", async () => {
    const wrapper = await mountPage();

    expect(statValue(wrapper, "Total monthly reserve")).toBe("150.00");
    expect(statValue(wrapper, "Replacement fund (CAPEX)")).toBe("100.00");
    expect(statValue(wrapper, "Maintenance fund (OPEX + buffer)")).toBe("50.00"); // 40.00 opex + 10.00 buffer
  });

  it("captions the CAPEX card with the real count of active assets contributing an estimate", async () => {
    const wrapper = await mountPage({
      summary: sampleSummary({ assets_without_estimate: ["Old fridge"] }),
      assets: [
        { id: 1, name: "Old fridge", status: "active" },
        { id: 2, name: "Dishwasher", status: "active" },
        { id: 3, name: "Retired heater", status: "inactive" },
      ],
    });

    expect(wrapper.text()).toContain("across 1 asset(s)");
  });

  it("shows the by-category breakdown table", async () => {
    const wrapper = await mountPage();

    const row = wrapper.find("table tbody tr");
    expect(row.text()).toContain("appliance");
    expect(row.text()).toContain("100.00");
    expect(row.text()).toContain("40.00");
    expect(row.text()).toContain("10.00");
  });

  it("warns about assets/plans excluded for lack of an estimate", async () => {
    const wrapper = await mountPage({
      summary: sampleSummary({
        assets_without_estimate: ["Old fridge"],
        plans_without_estimate: ["Generic checkup"],
      }),
    });

    expect(wrapper.text()).toContain("Old fridge");
    expect(wrapper.text()).toContain("Generic checkup");
  });

  it("shows no warning banner when nothing is missing an estimate", async () => {
    const wrapper = await mountPage();

    expect(wrapper.find(".warning-banner").exists()).toBe(false);
  });

  it("shows an empty state when there are no active assets or plans", async () => {
    const wrapper = await mountPage({
      summary: sampleSummary({ by_category: [] }),
    });

    expect(wrapper.text()).toContain("No active assets or plans registered yet.");
  });

  it("renders one bar per forecast month with an accessible label naming its due plans", async () => {
    const wrapper = await mountPage({
      forecast: [
        sampleForecastMonth({ month: "2026-12", total: "80.00", due: [
          { maintenance_plan_id: 1, plan_name: "Oil change", asset_name: "Car", expected_cost: "80.00", has_estimate: true },
        ] }),
        sampleForecastMonth({ month: "2027-01", total: "0.00", due: [] }),
      ],
    });

    const bars = wrapper.findAll(".budget-chart-bar");
    expect(bars).toHaveLength(2);
    expect(bars[0].attributes("aria-label")).toContain("Dec 2026");
    expect(bars[0].attributes("aria-label")).toContain("Car (Oil change)");
    expect(bars[1].attributes("aria-label")).toContain("nothing due");
  });

  it("shows the real sum of all forecasted months as the est. total caption", async () => {
    const wrapper = await mountPage({
      forecast: [
        sampleForecastMonth({ month: "2026-12", total: "80.00" }),
        sampleForecastMonth({ month: "2027-01", total: "20.00" }),
      ],
    });

    expect(wrapper.text()).toContain("100.00 est. total");
  });

  it("labels only the tallest bar directly with its value", async () => {
    const wrapper = await mountPage({
      forecast: [
        sampleForecastMonth({ month: "2026-12", total: "30.00" }),
        sampleForecastMonth({ month: "2027-01", total: "90.00" }),
      ],
    });

    const values = wrapper.findAll(".budget-chart-bar-value");
    expect(values).toHaveLength(1);
    expect(values[0].text()).toBe("90.00");
  });

  it("shows an empty state when no forecasted month has any disbursement", async () => {
    const wrapper = await mountPage({
      forecast: [sampleForecastMonth({ month: "2026-12", total: "0.00" })],
    });

    expect(wrapper.text()).toContain("No upcoming maintenance plans with a recurring schedule yet.");
    expect(wrapper.find(".budget-chart-bar").exists()).toBe(false);
  });

  it("toggles a plain table view of the forecast", async () => {
    const wrapper = await mountPage({
      forecast: [
        sampleForecastMonth({ month: "2026-12", total: "80.00", due: [
          { maintenance_plan_id: 1, plan_name: "Oil change", asset_name: "Car", expected_cost: "80.00", has_estimate: true },
        ] }),
      ],
    });

    expect(wrapper.findAll("table")).toHaveLength(1); // only the by-category table so far
    await wrapper.find(".link-button").trigger("click");

    const tables = wrapper.findAll("table");
    expect(tables).toHaveLength(2);
    expect(tables[1].text()).toContain("Dec 2026");
    expect(tables[1].text()).toContain("Car (Oil change)");
  });

  it("shows the API error message when loading fails", async () => {
    api.get.mockRejectedValue(new Error("Network error"));
    const wrapper = mount(BudgetPage);
    await flushPromises();

    expect(wrapper.text()).toContain("Network error");
  });
});
