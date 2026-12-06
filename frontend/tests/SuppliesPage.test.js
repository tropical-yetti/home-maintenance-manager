import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/api/client.js", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn() },
}));

import { api } from "../src/api/client.js";
import SuppliesPage from "../src/pages/SuppliesPage.vue";

function sampleSupply(overrides = {}) {
  return {
    id: 1,
    name: "Spare filter",
    sku: "SPF-01",
    description: null,
    unit: "unit",
    quantity_in_stock: 3,
    unit_cost: "12.50",
    ...overrides,
  };
}

function formInputs(wrapper) {
  return wrapper.find("form").findAll("input");
}

// Cards aren't in a fixed order (the toolbar's sort control can reorder them), so
// tests look a card up by its supply name rather than assuming a position.
function cardByName(wrapper, name) {
  return wrapper.findAll(".asset-card").find((c) => c.find("h3").text() === name);
}

function editButton(card) {
  return card.findAll("button").find((b) => b.text() === "Edit");
}

function deleteButton(card) {
  return card.findAll("button").find((b) => b.attributes("aria-label")?.startsWith("Delete "));
}

// The form only renders once the drawer is open — either via the "+ Add supply"
// button or by editing an existing card.
async function openNewSupplyForm(wrapper) {
  await wrapper.find(".page-header button").trigger("click");
}

async function mountWithData(supplies = [], planSupplyLinks = []) {
  api.get.mockImplementation((path) => {
    if (path === "/supplies") return Promise.resolve(supplies);
    return Promise.resolve(planSupplyLinks);
  });
  const wrapper = mount(SuppliesPage);
  await flushPromises();
  return wrapper;
}

describe("SuppliesPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.confirm = vi.fn(() => true);
  });

  it("shows an empty state when there are no supplies", async () => {
    const wrapper = await mountWithData([]);

    expect(wrapper.text()).toContain("No supplies yet.");
  });

  it("lists supplies, showing the unit cost or omitting it when unset", async () => {
    const wrapper = await mountWithData([
      sampleSupply(),
      sampleSupply({ id: 2, name: "Generic grease", sku: null, unit_cost: null }),
    ]);

    expect(cardByName(wrapper, "Spare filter").text()).toContain("12.50");
    expect(cardByName(wrapper, "Generic grease").text()).not.toContain("Unit cost:");
  });

  it("shows stock status badges: out of stock, in stock, and untracked", async () => {
    const wrapper = await mountWithData([
      sampleSupply({ quantity_in_stock: 0 }),
      sampleSupply({ id: 2, name: "Generic grease", quantity_in_stock: 3 }),
      sampleSupply({ id: 3, name: "Odd part", quantity_in_stock: null }),
    ]);

    expect(cardByName(wrapper, "Spare filter").find(".status-badge").text()).toBe("Out of stock");
    expect(cardByName(wrapper, "Generic grease").find(".status-badge").text()).toBe("In stock");
    expect(cardByName(wrapper, "Odd part").find(".status-badge").text()).toBe("Untracked");
  });

  it("shows the linked-to-plans count in the stat strip", async () => {
    const wrapper = await mountWithData(
      [sampleSupply({ id: 1 }), sampleSupply({ id: 2, name: "Generic grease" })],
      [{ id: 1, maintenance_plan_id: 10, supply_id: 1, default_quantity: 2 }]
    );

    const linkedCard = wrapper.findAll(".stat-card").find((c) => c.text().includes("Linked to plans"));
    expect(linkedCard.find(".stat-value").text()).toBe("1");
  });

  it("adjusts quantity via the +/- stepper, flooring at zero", async () => {
    const wrapper = await mountWithData([sampleSupply({ quantity_in_stock: 0 })]);
    api.put.mockResolvedValue({});

    const card = cardByName(wrapper, "Spare filter");
    await card.find("[aria-label='Increase quantity']").trigger("click");
    await flushPromises();

    expect(api.put).toHaveBeenCalledWith("/supplies/1", expect.objectContaining({ quantity_in_stock: 1 }));

    await card.find("[aria-label='Decrease quantity']").trigger("click");
    await card.find("[aria-label='Decrease quantity']").trigger("click");
    await flushPromises();

    expect(api.put).toHaveBeenLastCalledWith(
      "/supplies/1",
      expect.objectContaining({ quantity_in_stock: 0 })
    );
  });

  it("filters the card grid by stock status chip", async () => {
    const wrapper = await mountWithData([
      sampleSupply({ quantity_in_stock: 0 }),
      sampleSupply({ id: 2, name: "Generic grease", quantity_in_stock: 3 }),
    ]);

    const outOfStockChip = wrapper.findAll(".filter-chip").find((c) => c.text().startsWith("Out of stock"));
    await outOfStockChip.trigger("click");

    expect(wrapper.findAll(".asset-card h3").map((h) => h.text())).toEqual(["Spare filter"]);
  });

  it("filters the card grid by a free-text search query", async () => {
    const wrapper = await mountWithData([
      sampleSupply(),
      sampleSupply({ id: 2, name: "Generic grease", sku: null }),
    ]);

    await wrapper.find('input[type="search"]').setValue("spf-01");

    expect(wrapper.findAll(".asset-card h3").map((h) => h.text())).toEqual(["Spare filter"]);
  });

  it("creates a supply, nulling empty optional fields including unit cost", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});
    await openNewSupplyForm(wrapper);

    await formInputs(wrapper)[0].setValue("Spare filter");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/supplies", {
      name: "Spare filter",
      sku: null,
      description: null,
      unit: null,
      quantity_in_stock: null,
      unit_cost: null,
    });
  });

  it("creates a supply with a chosen unit cost", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});
    await openNewSupplyForm(wrapper);

    await formInputs(wrapper)[0].setValue("Spare filter");
    await formInputs(wrapper)[4].setValue("9.99");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith(
      "/supplies",
      expect.objectContaining({ unit_cost: 9.99 })
    );
  });

  it("entering edit mode pre-fills every field", async () => {
    const wrapper = await mountWithData([sampleSupply()]);

    await editButton(cardByName(wrapper, "Spare filter")).trigger("click");

    const inputs = formInputs(wrapper);
    expect(inputs[0].element.value).toBe("Spare filter");
    expect(inputs[1].element.value).toBe("SPF-01");
    expect(inputs[2].element.value).toBe("unit");
    expect(inputs[3].element.value).toBe("3");
    expect(inputs[4].element.value).toBe("12.50");
  });

  it("saving while editing calls PUT with the edited values", async () => {
    const wrapper = await mountWithData([sampleSupply()]);
    api.put.mockResolvedValue({});

    await editButton(cardByName(wrapper, "Spare filter")).trigger("click");
    await formInputs(wrapper)[3].setValue("10");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.put).toHaveBeenCalledWith(
      "/supplies/1",
      expect.objectContaining({ quantity_in_stock: 10 })
    );
  });

  it("deletes a supply after confirmation", async () => {
    const wrapper = await mountWithData([sampleSupply()]);
    api.del.mockResolvedValue(null);

    await deleteButton(cardByName(wrapper, "Spare filter")).trigger("click");
    await flushPromises();

    expect(api.del).toHaveBeenCalledWith("/supplies/1");
  });

  it("shows an error banner when the create request fails", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockRejectedValue(new Error("Name already exists"));
    await openNewSupplyForm(wrapper);

    await formInputs(wrapper)[0].setValue("Spare filter");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(wrapper.find(".error-banner").text()).toBe("Name already exists");
  });
});
