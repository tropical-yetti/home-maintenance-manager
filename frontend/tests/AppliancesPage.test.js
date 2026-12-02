import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/api/client.js", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn(), upload: vi.fn(), url: vi.fn() },
}));

import { api } from "../src/api/client.js";
import AppliancesPage from "../src/pages/AppliancesPage.vue";

function sampleAppliance(overrides = {}) {
  return {
    id: 1,
    name: "Washing Machine",
    brand: "Consul",
    model: "Facilite",
    description: "Front load",
    purchase_value: null,
    purchase_date: null,
    useful_life_years: null,
    instruction_manual_original_name: null,
    service_manual_original_name: null,
    ...overrides,
  };
}

function formInputs(wrapper) {
  return wrapper.find("form").findAll("input");
}

function setFileInput(input, file) {
  Object.defineProperty(input.element, "files", { value: [file], configurable: true });
  return input.trigger("change");
}

async function mountWithAppliances(appliances = []) {
  api.get.mockResolvedValue(appliances);
  const wrapper = mount(AppliancesPage);
  await flushPromises();
  return wrapper;
}

describe("AppliancesPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.confirm = vi.fn(() => true);
  });

  it("shows an empty state when there are no appliances", async () => {
    const wrapper = await mountWithAppliances([]);

    expect(wrapper.text()).toContain("No appliances yet.");
  });

  it("lists appliances, formatting brand/model and falling back to '—'", async () => {
    const wrapper = await mountWithAppliances([
      sampleAppliance(),
      sampleAppliance({ id: 2, name: "Rug", brand: null, model: null, description: null }),
    ]);

    const rows = wrapper.findAll("tbody tr");
    expect(rows[0].text()).toContain("Consul / Facilite");
    expect(rows[1].text()).toContain("Rug");
    expect(rows[1].text()).toContain("—");
  });

  it("creates an appliance with null for empty optional fields", async () => {
    const wrapper = await mountWithAppliances([]);
    api.post.mockResolvedValue({ id: 9 });

    const inputs = formInputs(wrapper);
    await inputs[0].setValue("Rug");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/appliances", {
      name: "Rug",
      brand: null,
      model: null,
      description: null,
      purchase_value: null,
      purchase_date: null,
      useful_life_years: null,
    });
    expect(api.upload).not.toHaveBeenCalled();
    expect(api.get).toHaveBeenCalledTimes(2); // initial load + reload after create
  });

  it("uploads the selected manual after creating the appliance", async () => {
    const wrapper = await mountWithAppliances([]);
    api.post.mockResolvedValue({ id: 9 });
    api.upload.mockResolvedValue({});

    await formInputs(wrapper)[0].setValue("Dryer");
    const file = new File(["pdf"], "manual.pdf", { type: "application/pdf" });
    await setFileInput(formInputs(wrapper)[6], file); // first file input = instruction manual
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.upload).toHaveBeenCalledWith("/appliances/9/manuals/instruction", file);
  });

  it("creates an appliance with purchase value/date/useful life", async () => {
    const wrapper = await mountWithAppliances([]);
    api.post.mockResolvedValue({ id: 9 });

    const inputs = formInputs(wrapper);
    await inputs[0].setValue("Refrigerator");
    await inputs[3].setValue("3499.90"); // purchase value
    await inputs[4].setValue("2024-03-15"); // purchase date
    await inputs[5].setValue("10"); // useful life years
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/appliances", {
      name: "Refrigerator",
      brand: null,
      model: null,
      description: null,
      purchase_value: 3499.9,
      purchase_date: "2024-03-15",
      useful_life_years: 10,
    });
  });

  it("lists appliances showing purchase info, falling back to '—'", async () => {
    const wrapper = await mountWithAppliances([
      sampleAppliance({
        purchase_value: "3499.9",
        purchase_date: "2024-03-15",
        useful_life_years: 10,
      }),
      sampleAppliance({ id: 2, name: "Rug" }),
    ]);

    const rows = wrapper.findAll("tbody tr");
    expect(rows[0].text()).toContain("3499.90");
    expect(rows[0].text()).toContain("2024-03-15");
    expect(rows[0].text()).toContain("10y");
    expect(rows[1].text()).toContain("—");
  });

  it("entering edit mode pre-fills the purchase fields", async () => {
    const wrapper = await mountWithAppliances([
      sampleAppliance({
        purchase_value: "3499.9",
        purchase_date: "2024-03-15",
        useful_life_years: 10,
      }),
    ]);

    await wrapper.find("tbody button").trigger("click"); // Edit

    const inputs = formInputs(wrapper);
    expect(inputs[3].element.value).toBe("3499.9");
    expect(inputs[4].element.value).toBe("2024-03-15");
    expect(inputs[5].element.value).toBe("10");
  });

  it("entering edit mode pre-fills the form and shows the current manual", async () => {
    const wrapper = await mountWithAppliances([
      sampleAppliance({ instruction_manual_original_name: "manual.pdf" }),
    ]);

    await wrapper.find("tbody button").trigger("click"); // Edit is the first button in the row

    const inputs = formInputs(wrapper);
    expect(inputs[0].element.value).toBe("Washing Machine");
    expect(inputs[1].element.value).toBe("Consul");
    expect(inputs[2].element.value).toBe("Facilite");
    expect(wrapper.text()).toContain("manual.pdf");
    expect(wrapper.text()).toContain("Edit appliance");
  });

  it("saving while editing calls PUT, not POST", async () => {
    const wrapper = await mountWithAppliances([sampleAppliance()]);
    api.put.mockResolvedValue({});

    await wrapper.find("tbody button").trigger("click"); // Edit
    await formInputs(wrapper)[0].setValue("Washing Machine XL");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.put).toHaveBeenCalledWith("/appliances/1", {
      name: "Washing Machine XL",
      brand: "Consul",
      model: "Facilite",
      description: "Front load",
      purchase_value: null,
      purchase_date: null,
      useful_life_years: null,
    });
    expect(api.post).not.toHaveBeenCalled();
  });

  it("removing a manual calls the delete endpoint and reloads", async () => {
    const wrapper = await mountWithAppliances([
      sampleAppliance({ instruction_manual_original_name: "manual.pdf" }),
    ]);
    api.del.mockResolvedValue({});

    await wrapper.find("tbody button").trigger("click"); // Edit
    await wrapper.find("button.danger").trigger("click"); // Remove (instruction manual)
    await flushPromises();

    expect(api.del).toHaveBeenCalledWith("/appliances/1/manuals/instruction");
  });

  it("deletes an appliance after confirmation, and reloads", async () => {
    const wrapper = await mountWithAppliances([sampleAppliance()]);
    api.del.mockResolvedValue(null);

    const deleteButton = wrapper.findAll("tbody button").find((b) => b.text() === "Delete");
    await deleteButton.trigger("click");
    await flushPromises();

    expect(window.confirm).toHaveBeenCalled();
    expect(api.del).toHaveBeenCalledWith("/appliances/1");
  });

  it("does not delete when the confirmation is declined", async () => {
    window.confirm = vi.fn(() => false);
    const wrapper = await mountWithAppliances([sampleAppliance()]);

    const deleteButton = wrapper.findAll("tbody button").find((b) => b.text() === "Delete");
    await deleteButton.trigger("click");
    await flushPromises();

    expect(api.del).not.toHaveBeenCalled();
  });

  it("shows an error banner when creating fails", async () => {
    const wrapper = await mountWithAppliances([]);
    api.post.mockRejectedValue(new Error("Name already exists"));

    await formInputs(wrapper)[0].setValue("Rug");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(wrapper.find(".error-banner").text()).toBe("Name already exists");
  });
});
