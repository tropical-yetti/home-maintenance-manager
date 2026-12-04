import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/api/client.js", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn(), upload: vi.fn(), url: vi.fn() },
}));

import { api } from "../src/api/client.js";
import AnnualReviewPage from "../src/pages/AnnualReviewPage.vue";

function sampleAsset(overrides = {}) {
  return {
    id: 1,
    name: "Fridge",
    category: "appliance",
    status: "active",
    replacement_value: "1200.00",
    useful_life_months: 120,
    pct_life_used: "40.00",
    replacement_alert: null,
    ...overrides,
  };
}

async function mountPage(assets = [sampleAsset()]) {
  api.get.mockImplementation((path) => {
    if (path === "/assets") return Promise.resolve(assets);
    return Promise.resolve([]);
  });
  const wrapper = mount(AnnualReviewPage);
  await flushPromises();
  return wrapper;
}

describe("AnnualReviewPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("loads only active assets", async () => {
    const wrapper = await mountPage([
      sampleAsset({ id: 1, name: "Fridge", status: "active" }),
      sampleAsset({ id: 2, name: "Old microwave", status: "retired" }),
    ]);

    expect(wrapper.text()).toContain("Fridge");
    expect(wrapper.text()).not.toContain("Old microwave");
  });

  it("shows an empty state when there are no active assets", async () => {
    const wrapper = await mountPage([]);

    expect(wrapper.text()).toContain("No active assets registered yet.");
  });

  it("pre-fills the current replacement_value and useful_life_months", async () => {
    const wrapper = await mountPage();

    const row = wrapper.find(".review-table tbody tr");
    expect(row.find('input[step="0.01"]').element.value).toBe("1200.00");
    expect(row.find('input[step="1"]').element.value).toBe("120");
  });

  it("disables Save until a value is edited", async () => {
    const wrapper = await mountPage();

    const saveButton = wrapper.find("button.primary");
    expect(saveButton.attributes("disabled")).toBeDefined();

    await wrapper.find('input[step="0.01"]').setValue("1500.00");
    expect(saveButton.attributes("disabled")).toBeUndefined();
    expect(saveButton.text()).toContain("Save changes (1)");
  });

  it("marks an edited row before saving", async () => {
    const wrapper = await mountPage();

    await wrapper.find('input[step="1"]').setValue("150");

    expect(wrapper.find(".review-table tbody tr").text()).toContain("Edited");
  });

  it("saves only the changed assets, sending the full asset payload with the new values", async () => {
    api.put.mockResolvedValue({});
    const wrapper = await mountPage([
      sampleAsset({ id: 1, name: "Fridge" }),
      sampleAsset({ id: 2, name: "Water heater", replacement_value: "800.00" }),
    ]);

    await wrapper.find('input[step="0.01"]').setValue("1500.00"); // only the first asset's row

    await wrapper.find("button.primary").trigger("click");
    await flushPromises();

    expect(api.put).toHaveBeenCalledTimes(1);
    const [path, payload] = api.put.mock.calls[0];
    expect(path).toBe("/assets/1");
    expect(payload.replacement_value).toBe(1500); // type="number" input casts via v-model
    expect(payload.name).toBe("Fridge"); // full asset shape, not just the edited fields
  });

  it("saves changes sequentially, not in parallel", async () => {
    const resolvers = [];
    api.put.mockImplementation(() => new Promise((resolve) => resolvers.push(resolve)));
    const wrapper = await mountPage([
      sampleAsset({ id: 1, name: "Fridge" }),
      sampleAsset({ id: 2, name: "Water heater" }),
    ]);

    const rows = wrapper.findAll(".review-table tbody tr");
    await rows[0].find('input[step="0.01"]').setValue("1500.00");
    await rows[1].find('input[step="0.01"]').setValue("900.00");

    wrapper.find("button.primary").trigger("click");
    await flushPromises();

    expect(api.put).toHaveBeenCalledTimes(1); // second call waits for the first to resolve
    resolvers[0]({});
    await flushPromises();
    expect(api.put).toHaveBeenCalledTimes(2);
    resolvers[1]({});
  });

  it("shows a replacement_alert badge when present", async () => {
    const wrapper = await mountPage([sampleAsset({ replacement_alert: "critical" })]);

    const badge = wrapper.find(".status-badge");
    expect(badge.text()).toBe("Critical");
    expect(badge.classes()).toContain("status-overdue");
  });

  it("navigates between assets in the sequential mobile card view", async () => {
    const wrapper = await mountPage([
      sampleAsset({ id: 1, name: "Fridge" }),
      sampleAsset({ id: 2, name: "Water heater" }),
    ]);

    const cards = wrapper.find(".review-cards");
    expect(cards.text()).toContain("Fridge");
    expect(cards.text()).toContain("1 / 2");

    await cards.findAll("button").find((b) => b.text() === "Next").trigger("click");

    expect(cards.text()).toContain("Water heater");
    expect(cards.text()).toContain("2 / 2");
  });

  it("shows the API error message when loading fails", async () => {
    api.get.mockRejectedValue(new Error("Network error"));
    const wrapper = mount(AnnualReviewPage);
    await flushPromises();

    expect(wrapper.text()).toContain("Network error");
  });
});
