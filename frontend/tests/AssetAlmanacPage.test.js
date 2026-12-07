import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

vi.mock("../src/api/client.js", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn(), upload: vi.fn(), url: vi.fn() },
}));

import { api } from "../src/api/client.js";
import AssetAlmanacPage from "../src/pages/AssetAlmanacPage.vue";

function sampleAsset(overrides = {}) {
  return {
    id: 1,
    name: "Car",
    brand: "Toyota",
    model: "Corolla",
    description: "Family car",
    category: "vehicle",
    status: "active",
    parent_id: null,
    instruction_manual_original_name: null,
    service_manual_original_name: null,
    tco: null,
    pct_life_used: null,
    fatigue_index: null,
    replacement_alert: null,
    ...overrides,
  };
}

function sampleWorkOrder(overrides = {}) {
  return {
    id: 1,
    asset_id: 1,
    maintenance_plan_id: null,
    provider_id: null,
    work_type: "corrective",
    performed_at: "2026-01-10",
    meter_at_execution: null,
    description: "Belt snapped",
    cost: "45.00",
    receipt_original_name: null,
    ...overrides,
  };
}

function testRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/assets", component: { template: "<div>stub</div>" } },
      { path: "/work-orders", component: { template: "<div>stub</div>" } },
      { path: "/assets/:id/almanac", component: AssetAlmanacPage },
    ],
  });
}

async function mountAt(id, { assets = [], workOrders = [], plans = [], providers = [], locations = [] } = {}) {
  api.get.mockImplementation((path) => {
    if (path === `/assets/${id}`) return Promise.resolve(assets.find((a) => a.id === id));
    if (path === "/assets") return Promise.resolve(assets);
    if (path === "/work-orders") return Promise.resolve(workOrders);
    if (path === "/maintenance-plans") return Promise.resolve(plans);
    if (path === "/service-providers") return Promise.resolve(providers);
    if (path === "/locations") return Promise.resolve(locations);
    return Promise.resolve([]);
  });
  const router = testRouter();
  router.push(`/assets/${id}/almanac`);
  await router.isReady();
  const wrapper = mount(AssetAlmanacPage, { global: { plugins: [router] } });
  await flushPromises();
  return wrapper;
}

describe("AssetAlmanacPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows the asset's name, category/status badges, brand/model and location", async () => {
    const wrapper = await mountAt(1, {
      assets: [sampleAsset({ location_id: 5 })],
      locations: [{ id: 5, name: "Garage" }],
    });

    expect(wrapper.find("h1").text()).toBe("Car");
    expect(wrapper.find(".badge-row .badge-neutral").text()).toBe("vehicle");
    const status = wrapper.find(".badge-row .status-badge");
    expect(status.text()).toBe("Active");
    expect(status.classes()).toContain("status-ok");
    const strip = wrapper.find(".attribute-strip").text();
    expect(strip).toContain("Toyota / Corolla");
    expect(strip).toContain("Garage");
  });

  it("hands editing off to the Assets drawer and logging to the Work Orders drawer", async () => {
    const wrapper = await mountAt(1, { assets: [sampleAsset()] });

    const links = wrapper.findAll(".button-link");
    expect(links.find((a) => a.text() === "Edit asset").attributes("href")).toBe("/assets?edit=1");
    expect(links.find((a) => a.text().includes("Log work order")).attributes("href")).toBe("/work-orders?asset=1");
  });

  it("flags an active asset whose warranty expires within 90 days", async () => {
    const soon = new Date();
    soon.setDate(soon.getDate() + 30);
    const iso = `${soon.getFullYear()}-${String(soon.getMonth() + 1).padStart(2, "0")}-${String(soon.getDate()).padStart(2, "0")}`;
    const wrapper = await mountAt(1, { assets: [sampleAsset({ warranty_expiry_date: iso })] });

    expect(wrapper.text()).toContain("Warranty expiring soon");
    expect(wrapper.find(".attribute-strip").text()).toContain(`Until ${iso}`);
  });

  it("doesn't flag a warranty far in the future", async () => {
    const wrapper = await mountAt(1, { assets: [sampleAsset({ warranty_expiry_date: "2099-01-01" })] });

    expect(wrapper.text()).not.toContain("Warranty expiring soon");
  });

  it("sums this asset's work order costs as total spent to date", async () => {
    const wrapper = await mountAt(1, {
      assets: [sampleAsset()],
      workOrders: [
        sampleWorkOrder({ id: 1, cost: "45.00" }),
        sampleWorkOrder({ id: 2, cost: "100.50" }),
        sampleWorkOrder({ id: 3, cost: "999.00", asset_id: 2 }), // other asset, excluded
      ],
    });

    expect(wrapper.find(".attribute-strip").text()).toContain("145.50");
  });

  it("links to the parent asset when this one is a sub-asset", async () => {
    const wrapper = await mountAt(2, {
      assets: [sampleAsset({ id: 1, name: "House" }), sampleAsset({ id: 2, name: "Roof", parent_id: 1 })],
    });

    const parentLink = wrapper.findAll("a").find((a) => a.text() === "House");
    expect(parentLink.attributes("href")).toBe("/assets/1/almanac");
  });

  it("lists sub-assets with links to their own almanac page", async () => {
    const wrapper = await mountAt(1, {
      assets: [
        sampleAsset({ id: 1, name: "House" }),
        sampleAsset({ id: 2, name: "Roof", parent_id: 1, category: "building" }),
      ],
    });

    const childLink = wrapper.findAll("a").find((a) => a.text() === "Roof");
    expect(childLink.attributes("href")).toBe("/assets/2/almanac");
  });

  it("shows 'no sub-assets' when there are none", async () => {
    const wrapper = await mountAt(1, { assets: [sampleAsset()] });

    expect(wrapper.text()).toContain("No sub-assets registered.");
  });

  it("shows manual attachments with download links", async () => {
    const wrapper = await mountAt(1, {
      assets: [sampleAsset({ instruction_manual_original_name: "manual.pdf" })],
    });

    expect(wrapper.text()).toContain("manual.pdf");
  });

  it("says there are no manuals when none are uploaded", async () => {
    const wrapper = await mountAt(1, { assets: [sampleAsset()] });

    expect(wrapper.text()).toContain("No manuals uploaded for this asset.");
  });

  it("lists this asset's work orders in the timeline, sorted newest first, resolving plan/provider names", async () => {
    const wrapper = await mountAt(1, {
      assets: [sampleAsset()],
      workOrders: [
        sampleWorkOrder({ id: 1, performed_at: "2026-01-10", maintenance_plan_id: 10 }),
        sampleWorkOrder({ id: 2, performed_at: "2026-03-01", asset_id: 1, provider_id: 100 }),
        sampleWorkOrder({ id: 3, performed_at: "2026-02-01", asset_id: 2 }), // other asset, excluded
      ],
      plans: [{ id: 10, name: "Oil change" }],
      providers: [{ id: 100, name: "João's Repairs" }],
    });

    const rows = wrapper.find(".timeline-table").findAll("tbody tr");
    expect(rows).toHaveLength(2);
    expect(rows[0].text()).toContain("2026-03-01");
    expect(rows[0].text()).toContain("João's Repairs");
    expect(rows[1].text()).toContain("2026-01-10");
    expect(rows[1].text()).toContain("Oil change");
  });

  it("shows a receipt link in the timeline when one is attached", async () => {
    const wrapper = await mountAt(1, {
      assets: [sampleAsset()],
      workOrders: [sampleWorkOrder({ receipt_original_name: "receipt.pdf" })],
    });

    const link = wrapper.find(".timeline-table .wo-receipt-flag");
    expect(link.attributes("title")).toBe("receipt.pdf");
    expect(link.attributes("aria-label")).toBe("Receipt: receipt.pdf");
  });

  it("shows an empty state when there are no work orders", async () => {
    const wrapper = await mountAt(1, { assets: [sampleAsset()] });

    expect(wrapper.text()).toContain("No work orders logged yet.");
  });

  it("filters the timeline by work type, with per-type counts", async () => {
    const wrapper = await mountAt(1, {
      assets: [sampleAsset()],
      workOrders: [
        sampleWorkOrder({ id: 1, work_type: "corrective", description: "Belt snapped" }),
        sampleWorkOrder({ id: 2, work_type: "preventive", description: "Oil change" }),
        sampleWorkOrder({ id: 3, work_type: "preventive", description: "Tire rotation" }),
      ],
    });

    const chips = wrapper.findAll(".filter-chip");
    expect(chips.map((c) => c.text())).toEqual(["All (3)", "Preventive (2)", "Corrective (1)", "Upgrade (0)"]);

    await chips[1].trigger("click");
    const rows = wrapper.find(".timeline-table").findAll("tbody tr");
    expect(rows).toHaveLength(2);
    expect(wrapper.find(".timeline-table").text()).not.toContain("Belt snapped");

    await chips[3].trigger("click");
    expect(wrapper.text()).toContain("No work orders of this type.");
  });

  it("shows TCO, life used, and fatigue index when the backend provides them", async () => {
    const wrapper = await mountAt(1, {
      assets: [
        sampleAsset({ tco: "1200.00", pct_life_used: "50.00", fatigue_index: "0.30" }),
      ],
    });

    const strip = wrapper.find(".attribute-strip").text();
    expect(strip).toContain("TCO");
    expect(strip).toContain("1200.00");
    expect(strip).toContain("Life used");
    expect(strip).toContain("50%");
    expect(strip).toContain("Fatigue index");
    expect(strip).toContain("0.30");
  });

  it("omits the financial indicators when none of the values are available", async () => {
    const wrapper = await mountAt(1, { assets: [sampleAsset()] });

    const strip = wrapper.find(".attribute-strip").text();
    expect(strip).not.toContain("TCO");
    expect(strip).not.toContain("Life used");
    expect(strip).not.toContain("Fatigue index");
  });

  it("shows a warning badge for a 'warning' replacement alert", async () => {
    const wrapper = await mountAt(1, { assets: [sampleAsset({ replacement_alert: "warning" })] });

    const badge = wrapper.find(".alert-badge");
    expect(badge.text()).toBe("Replacement advised");
    expect(badge.classes()).toContain("status-due_soon");
  });

  it("shows a critical badge for a 'critical' replacement alert", async () => {
    const wrapper = await mountAt(1, { assets: [sampleAsset({ replacement_alert: "critical" })] });

    const badge = wrapper.find(".alert-badge");
    expect(badge.text()).toBe("Critical: consider replacement");
    expect(badge.classes()).toContain("status-overdue");
  });

  it("shows no alert badge when replacement_alert is null", async () => {
    const wrapper = await mountAt(1, { assets: [sampleAsset()] });

    expect(wrapper.find(".alert-badge").exists()).toBe(false);
  });
});
