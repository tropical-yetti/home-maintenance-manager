import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/api/client.js", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn() },
}));

import { api } from "../src/api/client.js";
import ExtraordinaryMaintenancesPage from "../src/pages/ExtraordinaryMaintenancesPage.vue";

const appliances = [
  { id: 1, name: "Washing Machine" },
  { id: 2, name: "Air Conditioner" },
];
const maintenanceItems = [
  { id: 10, appliance_id: 1, name: "Belt replacement" },
  { id: 20, appliance_id: 2, name: "Filter cleaning" },
];

function sampleEntry(overrides = {}) {
  return {
    id: 1,
    appliance_id: 1,
    performed_at: "2026-01-10",
    description: "Belt snapped",
    replaced_maintenance_item_id: 10,
    notes: null,
    ...overrides,
  };
}

async function mountWithData(entries = []) {
  api.get.mockImplementation((path) => {
    if (path === "/extraordinary-maintenances") return Promise.resolve(entries);
    if (path === "/appliances") return Promise.resolve(appliances);
    return Promise.resolve(maintenanceItems);
  });
  const wrapper = mount(ExtraordinaryMaintenancesPage);
  await flushPromises();
  return wrapper;
}

function applianceSelect(wrapper) {
  return wrapper.findAll("select")[0];
}

function replacedItemSelect(wrapper) {
  return wrapper.findAll("select")[1];
}

describe("ExtraordinaryMaintenancesPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.confirm = vi.fn(() => true);
  });

  it("shows an empty state when there are no records", async () => {
    const wrapper = await mountWithData([]);

    expect(wrapper.text()).toContain("No extraordinary maintenance records yet.");
  });

  it("lists records, falling back to '—' when nothing was replaced", async () => {
    const wrapper = await mountWithData([
      sampleEntry(),
      sampleEntry({ id: 2, replaced_maintenance_item_id: null, description: "Routine check" }),
    ]);

    const rows = wrapper.findAll("tbody tr");
    expect(rows[0].text()).toContain("Washing Machine");
    expect(rows[0].text()).toContain("Belt replacement");
    expect(rows[1].text()).toContain("—");
  });

  it("disables the replaced-item select until an appliance is chosen", async () => {
    const wrapper = await mountWithData([]);

    expect(replacedItemSelect(wrapper).element.disabled).toBe(true);

    await applianceSelect(wrapper).setValue("1");

    expect(replacedItemSelect(wrapper).element.disabled).toBe(false);
  });

  it("filters the replaced-item options to the chosen appliance only", async () => {
    const wrapper = await mountWithData([]);

    await applianceSelect(wrapper).setValue("2");

    const optionLabels = replacedItemSelect(wrapper)
      .findAll("option")
      .map((o) => o.text());
    expect(optionLabels).toEqual(["None", "Filter cleaning"]);
  });

  it("resets the replaced item when the appliance changes", async () => {
    const wrapper = await mountWithData([]);

    await applianceSelect(wrapper).setValue("1");
    await replacedItemSelect(wrapper).setValue("10");
    expect(replacedItemSelect(wrapper).element.value).toBe("10");

    await applianceSelect(wrapper).setValue("2");

    expect(replacedItemSelect(wrapper).element.value).toBe("");
  });

  it("creates a record with the replaced item as a number, or null if none chosen", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});

    await applianceSelect(wrapper).setValue("1");
    await wrapper.find('input[type="date"]').setValue("2026-02-01");
    await wrapper.find("textarea").setValue("Belt snapped");
    await replacedItemSelect(wrapper).setValue("10");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/extraordinary-maintenances", {
      appliance_id: 1,
      performed_at: "2026-02-01",
      description: "Belt snapped",
      replaced_maintenance_item_id: 10,
      notes: null,
    });
  });

  it("entering edit mode pre-fills the form, including the replaced item", async () => {
    const wrapper = await mountWithData([sampleEntry()]);

    await wrapper.find("tbody button").trigger("click"); // Edit
    await flushPromises();

    expect(applianceSelect(wrapper).element.value).toBe("1");
    expect(wrapper.find('input[type="date"]').element.value).toBe("2026-01-10");
    expect(replacedItemSelect(wrapper).element.value).toBe("10");
  });

  it("deletes a record after confirmation", async () => {
    const wrapper = await mountWithData([sampleEntry()]);
    api.del.mockResolvedValue(null);

    const deleteButton = wrapper.findAll("tbody button").find((b) => b.text() === "Delete");
    await deleteButton.trigger("click");
    await flushPromises();

    expect(api.del).toHaveBeenCalledWith("/extraordinary-maintenances/1");
  });

  it("shows an error banner when the create request fails", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockRejectedValue(new Error("Invalid date"));

    await applianceSelect(wrapper).setValue("1");
    await wrapper.find('input[type="date"]').setValue("2026-02-01");
    await wrapper.find("textarea").setValue("Belt snapped");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(wrapper.find(".error-banner").text()).toBe("Invalid date");
  });
});
