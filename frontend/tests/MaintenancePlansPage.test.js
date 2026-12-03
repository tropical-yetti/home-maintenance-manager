import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/api/client.js", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn() },
}));

import { api } from "../src/api/client.js";
import MaintenancePlansPage from "../src/pages/MaintenancePlansPage.vue";

const asset = { id: 1, name: "Washing Machine" };

function sampleItem(overrides = {}) {
  return {
    id: 1,
    asset_id: 1,
    sku: "FLT-01",
    name: "Filter cleaning",
    description: null,
    interval_months: 6,
    interval_meter: null,
    estimated_cost: null,
    last_performed_at: null,
    last_performed_meter: null,
    ...overrides,
  };
}

function formInputs(wrapper) {
  return wrapper.find("form").findAll("input");
}

async function mountWithData(items = [], assets = [asset]) {
  api.get.mockImplementation((path) =>
    Promise.resolve(path === "/maintenance-plans" ? items : assets)
  );
  const wrapper = mount(MaintenancePlansPage);
  await flushPromises();
  return wrapper;
}

describe("MaintenancePlansPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.confirm = vi.fn(() => true);
  });

  it("shows an empty state when there are no items", async () => {
    const wrapper = await mountWithData([]);

    expect(wrapper.text()).toContain("No maintenance plans yet.");
  });

  it("lists items, resolving the asset name and falling back for missing fields", async () => {
    const wrapper = await mountWithData([
      sampleItem(),
      sampleItem({ id: 2, sku: null, last_performed_at: "2024-01-01" }),
    ]);

    const rows = wrapper.findAll("tbody tr");
    expect(rows[0].text()).toContain("Washing Machine");
    expect(rows[0].text()).toContain("FLT-01");
    expect(rows[1].text()).toContain("—"); // sku falls back
    expect(rows[1].text()).toContain("2024-01-01");
    expect(rows[0].text()).toContain("never");
  });

  it("creates an item with the right types, nulling empty optional fields", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});

    await wrapper.find("select").setValue("1");
    const inputs = formInputs(wrapper);
    await inputs[0].setValue("Filter cleaning");
    await inputs[2].setValue("6"); // interval_months (first number input)
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/maintenance-plans", {
      asset_id: 1,
      sku: null,
      name: "Filter cleaning",
      description: null,
      interval_months: 6,
      interval_meter: null,
      estimated_cost: null,
    });
  });

  it("creates an item with an estimated cost", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});

    await wrapper.find("select").setValue("1");
    const inputs = formInputs(wrapper);
    await inputs[0].setValue("Filter cleaning");
    await inputs[2].setValue("6"); // interval_months
    await inputs[4].setValue("89.90"); // estimated_cost
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/maintenance-plans", {
      asset_id: 1,
      sku: null,
      name: "Filter cleaning",
      description: null,
      interval_months: 6,
      interval_meter: null,
      estimated_cost: 89.9,
    });
  });

  it("creates an item with a meter-only interval", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});

    await wrapper.find("select").setValue("1");
    const inputs = formInputs(wrapper);
    await inputs[0].setValue("Oil change");
    await inputs[3].setValue("10000"); // interval_meter
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/maintenance-plans", {
      asset_id: 1,
      sku: null,
      name: "Oil change",
      description: null,
      interval_months: null,
      interval_meter: 10000,
      estimated_cost: null,
    });
  });

  it("shows an error and does not submit when both intervals are empty", async () => {
    const wrapper = await mountWithData([]);

    await wrapper.find("select").setValue("1");
    await formInputs(wrapper)[0].setValue("Oil change");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).not.toHaveBeenCalled();
    expect(wrapper.find(".error-banner").text()).toContain("at least one");
  });

  it("lists items showing the estimated cost, falling back to '—'", async () => {
    const wrapper = await mountWithData([
      sampleItem({ estimated_cost: "89.90" }),
      sampleItem({ id: 2 }),
    ]);

    const rows = wrapper.findAll("tbody tr");
    expect(rows[0].text()).toContain("89.90");
    expect(rows[1].text()).toContain("—");
  });

  it("entering edit mode pre-fills every field", async () => {
    const wrapper = await mountWithData([sampleItem({ estimated_cost: "89.90" })]);

    await wrapper.find("tbody button").trigger("click"); // Edit

    const inputs = formInputs(wrapper);
    expect(wrapper.find("select").element.value).toBe("1");
    expect(inputs[0].element.value).toBe("Filter cleaning");
    expect(inputs[1].element.value).toBe("FLT-01");
    expect(inputs[2].element.value).toBe("6");
    expect(inputs[4].element.value).toBe("89.90");
  });

  it("saving while editing calls PUT with the edited values", async () => {
    const wrapper = await mountWithData([sampleItem()]);
    api.put.mockResolvedValue({});

    await wrapper.find("tbody button").trigger("click"); // Edit
    await formInputs(wrapper)[2].setValue("12"); // interval_months
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.put).toHaveBeenCalledWith("/maintenance-plans/1", {
      asset_id: 1,
      sku: "FLT-01",
      name: "Filter cleaning",
      description: null,
      interval_months: 12,
      interval_meter: null,
      estimated_cost: null,
    });
  });

  it("deletes an item after confirmation", async () => {
    const wrapper = await mountWithData([sampleItem()]);
    api.del.mockResolvedValue(null);

    const deleteButton = wrapper.findAll("tbody button").find((b) => b.text() === "Delete");
    await deleteButton.trigger("click");
    await flushPromises();

    expect(api.del).toHaveBeenCalledWith("/maintenance-plans/1");
  });

  it("shows an error banner when the create request fails", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockRejectedValue(new Error("Invalid interval"));

    await wrapper.find("select").setValue("1");
    await formInputs(wrapper)[0].setValue("Filter cleaning");
    await formInputs(wrapper)[2].setValue("6");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(wrapper.find(".error-banner").text()).toBe("Invalid interval");
  });
});
