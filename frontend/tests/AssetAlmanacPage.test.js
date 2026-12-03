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
      { path: "/assets/:id/almanac", component: AssetAlmanacPage },
    ],
  });
}

async function mountAt(id, { assets = [], workOrders = [], plans = [], providers = [] } = {}) {
  api.get.mockImplementation((path) => {
    if (path === `/assets/${id}`) return Promise.resolve(assets.find((a) => a.id === id));
    if (path === "/assets") return Promise.resolve(assets);
    if (path === "/work-orders") return Promise.resolve(workOrders);
    if (path === "/maintenance-plans") return Promise.resolve(plans);
    if (path === "/service-providers") return Promise.resolve(providers);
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

  it("shows the asset's name, category/status and brand/model", async () => {
    const wrapper = await mountAt(1, { assets: [sampleAsset()] });

    expect(wrapper.text()).toContain("Car");
    expect(wrapper.text()).toContain("vehicle • active");
    expect(wrapper.text()).toContain("Toyota / Corolla");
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

    expect(wrapper.text()).toContain("receipt.pdf");
  });

  it("shows an empty state when there are no work orders", async () => {
    const wrapper = await mountAt(1, { assets: [sampleAsset()] });

    expect(wrapper.text()).toContain("No work orders logged yet.");
  });

  it("shows TCO, life used, and fatigue index when the backend provides them", async () => {
    const wrapper = await mountAt(1, {
      assets: [
        sampleAsset({ tco: "1200.00", pct_life_used: "50.00", fatigue_index: "0.30" }),
      ],
    });

    expect(wrapper.text()).toContain("TCO: 1200.00");
    expect(wrapper.text()).toContain("Life used: 50%");
    expect(wrapper.text()).toContain("Fatigue index: 0.30");
  });

  it("omits the financial indicators line when none of the values are available", async () => {
    const wrapper = await mountAt(1, { assets: [sampleAsset()] });

    expect(wrapper.text()).not.toContain("TCO:");
    expect(wrapper.text()).not.toContain("Life used:");
    expect(wrapper.text()).not.toContain("Fatigue index:");
  });

  it("shows a warning badge for a 'warning' replacement alert", async () => {
    const wrapper = await mountAt(1, { assets: [sampleAsset({ replacement_alert: "warning" })] });

    const badge = wrapper.find(".status-badge");
    expect(badge.text()).toBe("Replacement advised");
    expect(badge.classes()).toContain("status-due_soon");
  });

  it("shows a critical badge for a 'critical' replacement alert", async () => {
    const wrapper = await mountAt(1, { assets: [sampleAsset({ replacement_alert: "critical" })] });

    const badge = wrapper.find(".status-badge");
    expect(badge.text()).toBe("Critical: consider replacement");
    expect(badge.classes()).toContain("status-overdue");
  });

  it("shows no alert badge when replacement_alert is null", async () => {
    const wrapper = await mountAt(1, { assets: [sampleAsset()] });

    expect(wrapper.find(".status-badge").exists()).toBe(false);
  });
});
