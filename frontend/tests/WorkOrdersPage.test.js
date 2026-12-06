import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

vi.mock("../src/api/client.js", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn(), upload: vi.fn(), url: vi.fn() },
}));

import { api } from "../src/api/client.js";
import WorkOrdersPage from "../src/pages/WorkOrdersPage.vue";

const assets = [
  { id: 1, name: "Washing Machine", location_id: 1 },
  { id: 2, name: "Air Conditioner", location_id: null },
];
const locations = [{ id: 1, name: "Laundry Room" }];
const maintenancePlans = [
  { id: 10, asset_id: 1, name: "Belt replacement" },
  { id: 20, asset_id: 2, name: "Filter cleaning" },
];
const providers = [{ id: 100, name: "João's Repairs" }];
const supplies = [{ id: 1000, name: "Belt" }];

function sampleWorkOrder(overrides = {}) {
  return {
    id: 1,
    asset_id: 1,
    maintenance_plan_id: 10,
    provider_id: 100,
    work_type: "corrective",
    performed_at: "2026-01-10",
    meter_at_execution: null,
    description: "Belt snapped",
    cost: "45.00",
    extends_life_months: null,
    notes: null,
    supply_usages: [],
    receipt_original_name: null,
    ...overrides,
  };
}

function testRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/work-orders", component: { template: "<div>stub</div>" } }],
  });
}

async function mountWithData(workOrders = [], path = "/work-orders") {
  api.get.mockImplementation((path) => {
    if (path === "/work-orders") return Promise.resolve(workOrders);
    if (path === "/assets") return Promise.resolve(assets);
    if (path === "/locations") return Promise.resolve(locations);
    if (path === "/maintenance-plans") return Promise.resolve(maintenancePlans);
    if (path === "/service-providers") return Promise.resolve(providers);
    return Promise.resolve(supplies);
  });
  const router = testRouter();
  router.push(path);
  await router.isReady();
  const wrapper = mount(WorkOrdersPage, { global: { plugins: [router] } });
  await flushPromises();
  wrapper.router = router;
  return wrapper;
}

function selects(wrapper) {
  return wrapper.find("form").findAll("select");
}

function setFileInput(input, file) {
  Object.defineProperty(input.element, "files", { value: [file], configurable: true });
  return input.trigger("change");
}

// Cards aren't in a fixed order (the toolbar's sort control can reorder them), so
// tests look a card up by its description text rather than assuming a position —
// this model has no separate title field, so the description doubles as one.
function cardByName(wrapper, description) {
  return wrapper.findAll(".wo-card").find((c) => c.find("h3").text() === description);
}

function editButton(card) {
  return card.findAll("button").find((b) => b.text() === "Edit");
}

function deleteButton(card) {
  return card.findAll("button").find((b) => b.attributes("aria-label")?.startsWith("Delete "));
}

// The form only renders once the drawer is open — either via the "+ New work
// order" button or by editing an existing card.
async function openNewWorkOrderForm(wrapper) {
  await wrapper.find(".page-header button").trigger("click");
}

describe("WorkOrdersPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.confirm = vi.fn(() => true);
  });

  it("shows an empty state when there are no work orders", async () => {
    const wrapper = await mountWithData([]);

    expect(wrapper.text()).toContain("No work orders yet.");
  });

  it("the form is hidden until opened, and closes via the close button, Cancel, or the backdrop", async () => {
    const wrapper = await mountWithData([]);

    expect(wrapper.find("form").exists()).toBe(false);

    await openNewWorkOrderForm(wrapper);
    expect(wrapper.find("form").exists()).toBe(true);

    await wrapper.find(".form-drawer-close").trigger("click");
    expect(wrapper.find("form").exists()).toBe(false);

    await openNewWorkOrderForm(wrapper);
    await wrapper.find(".form-drawer-overlay").trigger("click");
    expect(wrapper.find("form").exists()).toBe(false);

    await openNewWorkOrderForm(wrapper);
    await wrapper
      .findAll("form button")
      .find((b) => b.text() === "Cancel")
      .trigger("click");
    expect(wrapper.find("form").exists()).toBe(false);
  });

  it("clicking inside the drawer does not close it", async () => {
    const wrapper = await mountWithData([]);
    await openNewWorkOrderForm(wrapper);

    await wrapper.find(".form-drawer").trigger("click");

    expect(wrapper.find("form").exists()).toBe(true);
  });

  it("the supply quantity stepper increments and decrements, never below 1", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});
    await openNewWorkOrderForm(wrapper);

    const [assetSelect] = selects(wrapper);
    await assetSelect.setValue("1");
    await wrapper.find('input[type="date"]').setValue("2026-02-01");
    await wrapper.find("textarea").setValue("Belt snapped");
    await wrapper
      .findAll("form button[type='button']")
      .find((b) => b.text() === "Add supply")
      .trigger("click");

    const quantityInput = wrapper.find(".stepper input");
    expect(quantityInput.element.value).toBe("1");

    const [decrement, increment] = wrapper.find(".stepper").findAll("button");
    await decrement.trigger("click"); // already at the floor of 1
    expect(quantityInput.element.value).toBe("1");

    await increment.trigger("click");
    await increment.trigger("click");
    expect(quantityInput.element.value).toBe("3");

    await decrement.trigger("click");
    expect(quantityInput.element.value).toBe("2");
  });

  it("lists work orders, resolving asset/location/plan/provider details", async () => {
    const wrapper = await mountWithData([
      sampleWorkOrder(),
      sampleWorkOrder({ id: 2, description: "Filter swap", maintenance_plan_id: null, provider_id: null, asset_id: 2 }),
    ]);

    const card = cardByName(wrapper, "Belt snapped");
    expect(card.text()).toContain("Washing Machine");
    expect(card.text()).toContain("Laundry Room");
    expect(card.text()).toContain("Belt replacement");
    expect(card.text()).toContain("João's Repairs");

    const other = cardByName(wrapper, "Filter swap");
    expect(other.text()).toContain("Air Conditioner");
    expect(other.text()).not.toContain("Plan:");
  });

  it("shows the stat strip: total, past 90 days, and total spent", async () => {
    const recent = new Date(Date.now() - 10 * 24 * 60 * 60 * 1000).toISOString().slice(0, 10);
    const wrapper = await mountWithData([
      sampleWorkOrder({ performed_at: recent, cost: "45.00" }),
      sampleWorkOrder({ id: 2, description: "Old job", performed_at: "2000-01-01", cost: "10.00" }),
    ]);

    const statValue = (label) =>
      wrapper.findAll(".stat-card").find((c) => c.text().includes(label)).find(".stat-value").text();

    expect(statValue("Total work orders")).toBe("2");
    expect(statValue("Past 90 days")).toBe("1");
    expect(statValue("Total spent")).toBe("55.00");
  });

  it("filters the card list by work type chip", async () => {
    const wrapper = await mountWithData([
      sampleWorkOrder({ work_type: "corrective" }),
      sampleWorkOrder({ id: 2, description: "Filter swap", work_type: "preventive" }),
    ]);

    const preventiveChip = wrapper.findAll(".filter-chip").find((c) => c.text().startsWith("Preventive"));
    await preventiveChip.trigger("click");

    expect(wrapper.findAll(".wo-card h3").map((h) => h.text())).toEqual(["Filter swap"]);
  });

  it("filters the card list by a free-text search query", async () => {
    const wrapper = await mountWithData([
      sampleWorkOrder(),
      sampleWorkOrder({ id: 2, description: "Filter swap" }),
    ]);

    await wrapper.find('input[type="search"]').setValue("belt snapped");

    expect(wrapper.findAll(".wo-card h3").map((h) => h.text())).toEqual(["Belt snapped"]);
  });

  it("disables the plan select until an asset is chosen, and filters its options", async () => {
    const wrapper = await mountWithData([]);
    await openNewWorkOrderForm(wrapper);
    const [assetSelect, planSelect] = selects(wrapper);

    expect(planSelect.element.disabled).toBe(true);

    await assetSelect.setValue("2");

    expect(planSelect.element.disabled).toBe(false);
    const optionLabels = planSelect.findAll("option").map((o) => o.text());
    expect(optionLabels).toEqual(["None", "Filter cleaning"]);
  });

  it("opens the drawer pre-filled with the asset from ?asset= (the Almanac's Log work order handoff)", async () => {
    const wrapper = await mountWithData([], "/work-orders?asset=2");

    expect(wrapper.find(".form-drawer.open").exists()).toBe(true);
    expect(selects(wrapper)[0].element.value).toBe("2");
    expect(wrapper.router.currentRoute.value.query).toEqual({});
  });

  it("keeps the drawer closed without a ?asset= query", async () => {
    const wrapper = await mountWithData([]);

    expect(wrapper.find(".form-drawer.open").exists()).toBe(false);
  });

  it("calls out corrective work in the warning color and keeps preventive neutral", async () => {
    const wrapper = await mountWithData([
      sampleWorkOrder({ id: 1, description: "Belt snapped", work_type: "corrective" }),
      sampleWorkOrder({ id: 2, description: "Filter swap", work_type: "preventive" }),
    ]);

    const corrective = cardByName(wrapper, "Belt snapped").find(".status-due_soon");
    expect(corrective.text()).toBe("Corrective");
    const preventive = cardByName(wrapper, "Filter swap").find(".badge-neutral");
    expect(preventive.text()).toBe("Preventive");
  });

  it("resets the plan when the asset changes", async () => {
    const wrapper = await mountWithData([]);
    await openNewWorkOrderForm(wrapper);
    const [assetSelect, planSelect] = selects(wrapper);

    await assetSelect.setValue("1");
    await planSelect.setValue("10");
    expect(planSelect.element.value).toBe("10");

    await assetSelect.setValue("2");

    expect(planSelect.element.value).toBe("");
  });

  it("creates a work order defaulting cost to 0.00 when left blank", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});
    await openNewWorkOrderForm(wrapper);

    const [assetSelect] = selects(wrapper);
    await assetSelect.setValue("1");
    await wrapper.find('input[type="date"]').setValue("2026-02-01");
    await wrapper.find("textarea").setValue("Belt snapped");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/work-orders", {
      asset_id: 1,
      maintenance_plan_id: null,
      provider_id: null,
      work_type: "corrective",
      performed_at: "2026-02-01",
      meter_at_execution: null,
      description: "Belt snapped",
      cost: "0.00",
      extends_life_months: null,
      notes: null,
      supply_usages: [],
    });
  });

  it("includes meter_at_execution when set", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});
    await openNewWorkOrderForm(wrapper);

    const [assetSelect] = selects(wrapper);
    await assetSelect.setValue("1");
    await wrapper.find('input[type="date"]').setValue("2026-02-01");
    await wrapper.find("textarea").setValue("Belt snapped");
    const numberInputs = wrapper.find("form").findAll('input[type="number"]');
    await numberInputs[1].setValue("15500"); // meter_at_execution (after cost)
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith(
      "/work-orders",
      expect.objectContaining({ meter_at_execution: 15500 })
    );
  });

  it("shows the extends-life-months field only for upgrade work orders", async () => {
    const wrapper = await mountWithData([]);
    await openNewWorkOrderForm(wrapper);
    const workTypeSelect = selects(wrapper)[2];

    expect(wrapper.text()).not.toContain("Extends useful life");

    await workTypeSelect.setValue("upgrade");

    expect(wrapper.text()).toContain("Extends useful life");
  });

  it("adds a supply usage row and includes it in the create payload", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});
    await openNewWorkOrderForm(wrapper);

    const [assetSelect] = selects(wrapper);
    await assetSelect.setValue("1");
    await wrapper.find('input[type="date"]').setValue("2026-02-01");
    await wrapper.find("textarea").setValue("Belt snapped");
    await wrapper
      .findAll("form button[type='button']")
      .find((b) => b.text() === "Add supply")
      .trigger("click");

    const usageSelect = selects(wrapper).at(-1);
    await usageSelect.setValue("1000");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith(
      "/work-orders",
      expect.objectContaining({
        supply_usages: [{ supply_id: 1000, quantity_used: 1 }],
      })
    );
  });

  it("entering edit mode pre-fills the form, including supply usages", async () => {
    const wrapper = await mountWithData([
      sampleWorkOrder({ supply_usages: [{ id: 1, supply_id: 1000, quantity_used: 2 }] }),
    ]);

    await editButton(cardByName(wrapper, "Belt snapped")).trigger("click");
    await flushPromises();

    const [assetSelect, planSelect, , providerSelect] = selects(wrapper);
    expect(assetSelect.element.value).toBe("1");
    expect(planSelect.element.value).toBe("10");
    expect(providerSelect.element.value).toBe("100");
    expect(wrapper.find('input[type="date"]').element.value).toBe("2026-01-10");
  });

  it("uploads the selected receipt after creating the work order", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({ id: 9 });
    api.upload.mockResolvedValue({});
    await openNewWorkOrderForm(wrapper);

    const [assetSelect] = selects(wrapper);
    await assetSelect.setValue("1");
    await wrapper.find('input[type="date"]').setValue("2026-02-01");
    await wrapper.find("textarea").setValue("Belt snapped");
    const file = new File(["pdf"], "receipt.pdf", { type: "application/pdf" });
    await setFileInput(wrapper.find('input[type="file"]'), file);
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.upload).toHaveBeenCalledWith("/work-orders/9/receipt", file);
  });

  it("shows the existing receipt in edit mode with a remove action", async () => {
    const wrapper = await mountWithData([
      sampleWorkOrder({ receipt_original_name: "receipt.pdf" }),
    ]);
    api.del.mockResolvedValue({});

    await editButton(cardByName(wrapper, "Belt snapped")).trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("receipt.pdf");

    await wrapper.find(".form-drawer button.danger").trigger("click"); // Remove receipt
    await flushPromises();

    expect(api.del).toHaveBeenCalledWith("/work-orders/1/receipt");
  });

  it("deletes a work order after confirmation", async () => {
    const wrapper = await mountWithData([sampleWorkOrder()]);
    api.del.mockResolvedValue(null);

    await deleteButton(cardByName(wrapper, "Belt snapped")).trigger("click");
    await flushPromises();

    expect(api.del).toHaveBeenCalledWith("/work-orders/1");
  });

  it("shows an error banner when the create request fails", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockRejectedValue(new Error("Invalid date"));
    await openNewWorkOrderForm(wrapper);

    const [assetSelect] = selects(wrapper);
    await assetSelect.setValue("1");
    await wrapper.find('input[type="date"]').setValue("2026-02-01");
    await wrapper.find("textarea").setValue("Belt snapped");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(wrapper.find(".error-banner").text()).toBe("Invalid date");
  });
});
