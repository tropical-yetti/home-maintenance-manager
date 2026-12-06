import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/api/client.js", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn() },
}));

import { api } from "../src/api/client.js";
import MaintenancePlansPage from "../src/pages/MaintenancePlansPage.vue";

const asset = { id: 1, name: "Washing Machine", location_id: null };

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

// Cards aren't in a fixed order (the toolbar's sort control can reorder them), so
// tests look a card up by its plan name rather than assuming a position.
function cardByName(wrapper, name) {
  return wrapper.findAll(".plan-card").find((c) => c.find("h3").text() === name);
}

function editButton(card) {
  return card.findAll("button").find((b) => b.text() === "Edit");
}

function deleteButton(card) {
  return card.findAll("button").find((b) => b.attributes("aria-label")?.startsWith("Delete "));
}

// The form only renders once the drawer is open — either via the "+ New plan"
// button or by editing an existing card.
async function openNewPlanForm(wrapper) {
  await wrapper.find(".page-header button").trigger("click");
}

async function mountWithData(items = [], assets = [asset], locations = []) {
  api.get.mockImplementation((path) => {
    if (path === "/maintenance-plans") return Promise.resolve(items);
    if (path === "/assets") return Promise.resolve(assets);
    return Promise.resolve(locations);
  });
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
      sampleItem({ id: 2, name: "Coil cleaning", sku: null, last_performed_at: "2024-01-01" }),
    ]);

    const filterCleaning = cardByName(wrapper, "Filter cleaning");
    expect(filterCleaning.text()).toContain("Washing Machine");
    expect(filterCleaning.text()).toContain("FLT-01");
    expect(filterCleaning.text()).toContain("never");

    const coilCleaning = cardByName(wrapper, "Coil cleaning");
    expect(coilCleaning.text()).not.toContain("SKU:"); // sku falls back to nothing shown
    expect(coilCleaning.text()).toContain("2024-01-01");
  });

  it("creates an item with the right types, nulling empty optional fields", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});
    await openNewPlanForm(wrapper);

    await wrapper.find("form select").setValue("1");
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
    await openNewPlanForm(wrapper);

    await wrapper.find("form select").setValue("1");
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
    await openNewPlanForm(wrapper);

    await wrapper.find("form select").setValue("1");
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
    await openNewPlanForm(wrapper);

    await wrapper.find("form select").setValue("1");
    await formInputs(wrapper)[0].setValue("Oil change");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).not.toHaveBeenCalled();
    expect(wrapper.find(".error-banner").text()).toContain("at least one");
  });

  it("lists items showing the estimated cost, omitting it when unset", async () => {
    const wrapper = await mountWithData([
      sampleItem({ estimated_cost: "89.90" }),
      sampleItem({ id: 2, name: "Coil cleaning" }),
    ]);

    expect(cardByName(wrapper, "Filter cleaning").text()).toContain("89.90");
    expect(cardByName(wrapper, "Coil cleaning").text()).not.toContain("Est. cost:");
  });

  it("entering edit mode pre-fills every field", async () => {
    const wrapper = await mountWithData([sampleItem({ estimated_cost: "89.90" })]);

    await editButton(cardByName(wrapper, "Filter cleaning")).trigger("click");

    const inputs = formInputs(wrapper);
    expect(wrapper.find("form select").element.value).toBe("1");
    expect(inputs[0].element.value).toBe("Filter cleaning");
    expect(inputs[1].element.value).toBe("FLT-01");
    expect(inputs[2].element.value).toBe("6");
    expect(inputs[4].element.value).toBe("89.90");
  });

  it("saving while editing calls PUT with the edited values", async () => {
    const wrapper = await mountWithData([sampleItem()]);
    api.put.mockResolvedValue({});

    await editButton(cardByName(wrapper, "Filter cleaning")).trigger("click");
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

    await deleteButton(cardByName(wrapper, "Filter cleaning")).trigger("click");
    await flushPromises();

    expect(api.del).toHaveBeenCalledWith("/maintenance-plans/1");
  });

  it("shows an error banner when the create request fails", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockRejectedValue(new Error("Invalid interval"));
    await openNewPlanForm(wrapper);

    await wrapper.find("form select").setValue("1");
    await formInputs(wrapper)[0].setValue("Filter cleaning");
    await formInputs(wrapper)[2].setValue("6");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(wrapper.find(".error-banner").text()).toBe("Invalid interval");
  });

  it("filters the card grid by cadence chip", async () => {
    const wrapper = await mountWithData([
      sampleItem({ interval_months: 6, interval_meter: null }),
      sampleItem({ id: 2, name: "Oil change", interval_months: null, interval_meter: 10000 }),
    ]);

    const meterChip = wrapper.findAll(".filter-chip").find((c) => c.text().startsWith("Meter-based"));
    await meterChip.trigger("click");

    const names = wrapper.findAll(".plan-card h3").map((h) => h.text());
    expect(names).toEqual(["Oil change"]);
  });

  it("sorts the card grid by the selected field and direction", async () => {
    const wrapper = await mountWithData([
      sampleItem({ name: "Filter cleaning" }),
      sampleItem({ id: 2, name: "Coil cleaning" }),
    ]);

    expect(wrapper.findAll(".plan-card h3").map((h) => h.text())).toEqual([
      "Coil cleaning",
      "Filter cleaning",
    ]);

    await wrapper.find(".sort-direction-toggle").trigger("click");
    expect(wrapper.findAll(".plan-card h3").map((h) => h.text())).toEqual([
      "Filter cleaning",
      "Coil cleaning",
    ]);
  });

  it("closes the drawer via Cancel, the close button, and the overlay", async () => {
    const wrapper = await mountWithData([]);

    await openNewPlanForm(wrapper);
    expect(wrapper.find(".form-drawer").exists()).toBe(true);
    await wrapper.find(".form-drawer-close").trigger("click");
    expect(wrapper.find(".form-drawer").exists()).toBe(false);

    await openNewPlanForm(wrapper);
    await wrapper.find("form button[type='button']").trigger("click"); // Cancel
    expect(wrapper.find(".form-drawer").exists()).toBe(false);

    await openNewPlanForm(wrapper);
    await wrapper.find(".form-drawer-overlay").trigger("click");
    expect(wrapper.find(".form-drawer").exists()).toBe(false);
  });
});
