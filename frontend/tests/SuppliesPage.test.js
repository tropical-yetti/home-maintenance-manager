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

async function mountWithData(supplies = []) {
  api.get.mockResolvedValue(supplies);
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

  it("lists supplies, showing the unit cost or falling back to '—'", async () => {
    const wrapper = await mountWithData([
      sampleSupply(),
      sampleSupply({ id: 2, name: "Generic grease", sku: null, unit_cost: null }),
    ]);

    const rows = wrapper.findAll("tbody tr");
    expect(rows[0].text()).toContain("12.50");
    expect(rows[1].text()).toContain("—");
  });

  it("creates a supply, nulling empty optional fields including unit cost", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});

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

    await wrapper.find("tbody button").trigger("click"); // Edit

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

    await wrapper.find("tbody button").trigger("click"); // Edit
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

    const deleteButton = wrapper.findAll("tbody button").find((b) => b.text() === "Delete");
    await deleteButton.trigger("click");
    await flushPromises();

    expect(api.del).toHaveBeenCalledWith("/supplies/1");
  });

  it("shows an error banner when the create request fails", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockRejectedValue(new Error("Name already exists"));

    await formInputs(wrapper)[0].setValue("Spare filter");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(wrapper.find(".error-banner").text()).toBe("Name already exists");
  });
});
