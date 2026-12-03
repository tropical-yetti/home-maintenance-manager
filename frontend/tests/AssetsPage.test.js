import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

vi.mock("../src/api/client.js", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn(), upload: vi.fn(), url: vi.fn() },
}));

import { api } from "../src/api/client.js";
import AssetsPage from "../src/pages/AssetsPage.vue";

const Stub = { template: "<div>stub</div>" };

function testRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/assets", component: Stub },
      { path: "/assets/:id/almanac", component: Stub },
    ],
  });
}

function sampleAsset(overrides = {}) {
  return {
    id: 1,
    name: "Washing Machine",
    brand: "Consul",
    model: "Facilite",
    description: "Front load",
    category: "appliance",
    status: "active",
    location_id: null,
    parent_id: null,
    purchase_value: null,
    purchase_date: null,
    useful_life_months: null,
    warranty_expiry_date: null,
    replacement_value: null,
    residual_value: "0.00",
    current_meter: null,
    meter_unit: null,
    instruction_manual_original_name: null,
    service_manual_original_name: null,
    replacement_alert: null,
    ...overrides,
  };
}

function formInputs(wrapper) {
  return wrapper.find("form").findAll("input");
}

function formSelects(wrapper) {
  return wrapper.find("form").findAll("select");
}

function setFileInput(input, file) {
  Object.defineProperty(input.element, "files", { value: [file], configurable: true });
  return input.trigger("change");
}

async function mountWithAssets(assets = [], locations = []) {
  api.get.mockImplementation((path) =>
    Promise.resolve(path === "/locations" ? locations : assets)
  );
  const router = testRouter();
  router.push("/assets");
  await router.isReady();
  const wrapper = mount(AssetsPage, { global: { plugins: [router] } });
  await flushPromises();
  return wrapper;
}

const basePayload = {
  brand: null,
  model: null,
  description: null,
  category: "appliance",
  status: "active",
  location_id: null,
  parent_id: null,
  purchase_value: null,
  purchase_date: null,
  useful_life_months: null,
  warranty_expiry_date: null,
  replacement_value: null,
  residual_value: 0,
  current_meter: null,
  meter_unit: null,
};

describe("AssetsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.confirm = vi.fn(() => true);
  });

  it("shows an empty state when there are no assets", async () => {
    const wrapper = await mountWithAssets([]);

    expect(wrapper.text()).toContain("No assets yet.");
  });

  it("lists assets, formatting brand/model and falling back to '—'", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset(),
      sampleAsset({ id: 2, name: "Rug", brand: null, model: null, description: null }),
    ]);

    const rows = wrapper.findAll("tbody tr");
    expect(rows[0].text()).toContain("Consul / Facilite");
    expect(rows[1].text()).toContain("Rug");
    expect(rows[1].text()).toContain("—");
  });

  it("lists assets showing category/status and location, falling back to '—'", async () => {
    const wrapper = await mountWithAssets(
      [
        sampleAsset({ category: "vehicle", status: "in_maintenance", location_id: 5 }),
        sampleAsset({ id: 2, name: "Rug" }),
      ],
      [{ id: 5, name: "Garage" }]
    );

    const rows = wrapper.findAll("tbody tr");
    expect(rows[0].text()).toContain("vehicle • in_maintenance");
    expect(rows[0].text()).toContain("Garage");
    expect(rows[1].text()).toContain("appliance • active");
    expect(rows[1].text()).toContain("—");
  });

  it("links each row to its asset's almanac page", async () => {
    const wrapper = await mountWithAssets([sampleAsset({ id: 7 })]);

    const link = wrapper.find("tbody a");
    expect(link.text()).toBe("Almanac");
    expect(link.attributes("href")).toBe("/assets/7/almanac");
  });

  it("creates an asset with null for empty optional fields", async () => {
    const wrapper = await mountWithAssets([]);
    api.post.mockResolvedValue({ id: 9 });

    const inputs = formInputs(wrapper);
    await inputs[0].setValue("Rug");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/assets", { name: "Rug", ...basePayload });
    expect(api.upload).not.toHaveBeenCalled();
    expect(api.get).toHaveBeenCalledTimes(4); // initial load (assets+locations) + reload after create
  });

  it("creates an asset with a chosen category, status, location and parent", async () => {
    const existingAsset = sampleAsset({ id: 7, name: "Car" });
    const wrapper = await mountWithAssets([existingAsset], [{ id: 5, name: "Garage" }]);
    api.post.mockResolvedValue({ id: 9 });

    const inputs = formInputs(wrapper);
    const selects = formSelects(wrapper);
    await inputs[0].setValue("Tire set");
    await selects[0].setValue("vehicle"); // category
    await selects[1].setValue("in_maintenance"); // status
    await selects[2].setValue("5"); // location
    await selects[3].setValue("7"); // parent asset
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/assets", {
      ...basePayload,
      name: "Tire set",
      category: "vehicle",
      status: "in_maintenance",
      location_id: 5,
      parent_id: 7,
    });
  });

  it("offers every other asset as a parent candidate, excluding the one being edited", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({ id: 1, name: "Car" }),
      sampleAsset({ id: 2, name: "Tire set" }),
    ]);

    await wrapper.findAll("tbody button")[0].trigger("click"); // Edit the first row (id 1)

    const parentSelect = formSelects(wrapper)[3];
    const optionTexts = parentSelect.findAll("option").map((o) => o.text());
    expect(optionTexts).toContain("Tire set");
    expect(optionTexts).not.toContain("Car");
  });

  it("uploads the selected manual after creating the asset", async () => {
    const wrapper = await mountWithAssets([]);
    api.post.mockResolvedValue({ id: 9 });
    api.upload.mockResolvedValue({});

    await formInputs(wrapper)[0].setValue("Dryer");
    const file = new File(["pdf"], "manual.pdf", { type: "application/pdf" });
    await setFileInput(wrapper.find('input[type="file"]'), file); // first file input = instruction manual
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.upload).toHaveBeenCalledWith("/assets/9/manuals/instruction", file);
  });

  it("creates an asset with purchase value/date/useful life", async () => {
    const wrapper = await mountWithAssets([]);
    api.post.mockResolvedValue({ id: 9 });

    const inputs = formInputs(wrapper);
    await inputs[0].setValue("Refrigerator");
    await inputs[3].setValue("3499.90"); // purchase value
    await inputs[4].setValue("2024-03-15"); // purchase date
    await inputs[5].setValue("120"); // useful life months
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/assets", {
      ...basePayload,
      name: "Refrigerator",
      purchase_value: 3499.9,
      purchase_date: "2024-03-15",
      useful_life_months: 120,
    });
  });

  it("creates an asset with a current meter reading and unit", async () => {
    const wrapper = await mountWithAssets([]);
    api.post.mockResolvedValue({ id: 9 });

    await formInputs(wrapper)[0].setValue("Car");
    await formSelects(wrapper)[0].setValue("vehicle"); // reveals the odometer fields
    const inputs = formInputs(wrapper);
    await inputs[9].setValue("15000"); // current meter
    await inputs[10].setValue("km"); // meter unit
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/assets", {
      ...basePayload,
      name: "Car",
      category: "vehicle",
      current_meter: 15000,
      meter_unit: "km",
    });
  });

  it("hides the meter/odometer fields by default outside the vehicle category", async () => {
    const wrapper = await mountWithAssets([]);

    expect(wrapper.text()).not.toContain("Current meter reading");
    expect(wrapper.text()).toContain("Track a meter reading");

    await formSelects(wrapper)[0].setValue("vehicle");

    expect(wrapper.text()).toContain("Odometer reading");
    expect(wrapper.text()).not.toContain("Track a meter reading");
  });

  it("reveals the meter fields on demand via the toggle button, for a non-vehicle category", async () => {
    const wrapper = await mountWithAssets([]);

    await wrapper
      .findAll("form button[type='button']")
      .find((b) => b.text() === "+ Track a meter reading")
      .trigger("click");

    expect(wrapper.text()).toContain("Current meter reading");
  });

  it("entering edit mode shows the meter fields immediately when already set, even outside vehicle", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({ category: "appliance", current_meter: 500, meter_unit: "hours" }),
    ]);

    await wrapper.find("tbody button").trigger("click"); // Edit

    expect(wrapper.text()).toContain("Current meter reading");
    const inputs = formInputs(wrapper);
    expect(inputs[9].element.value).toBe("500");
    expect(inputs[10].element.value).toBe("hours");
  });

  it("creates an asset with warranty/replacement/residual values", async () => {
    const wrapper = await mountWithAssets([]);
    api.post.mockResolvedValue({ id: 9 });

    const inputs = formInputs(wrapper);
    await inputs[0].setValue("Water heater");
    await inputs[6].setValue("2027-06-01"); // warranty expiry
    await inputs[7].setValue("1200.00"); // replacement value
    await inputs[8].setValue("50.00"); // residual value
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/assets", {
      ...basePayload,
      name: "Water heater",
      warranty_expiry_date: "2027-06-01",
      replacement_value: 1200,
      residual_value: 50,
    });
  });

  it("lists assets showing warranty/replacement info, omitting a zero residual value", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({
        warranty_expiry_date: "2027-06-01",
        replacement_value: "1200.00",
        residual_value: "50.00",
      }),
      sampleAsset({ id: 2, name: "Rug" }),
    ]);

    const rows = wrapper.findAll("tbody tr");
    expect(rows[0].text()).toContain("Warranty until 2027-06-01");
    expect(rows[0].text()).toContain("Replacement 1200.00");
    expect(rows[0].text()).toContain("Residual 50.00");
    expect(rows[1].text()).toContain("—");
    expect(rows[1].text()).not.toContain("Residual 0.00");
  });

  it("shows a warning or critical badge in the Alert column based on replacement_alert", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({ replacement_alert: "warning" }),
      sampleAsset({ id: 2, name: "Rug", replacement_alert: "critical" }),
      sampleAsset({ id: 3, name: "Lamp" }),
    ]);

    const rows = wrapper.findAll("tbody tr");
    const warningBadge = rows[0].find(".status-badge");
    expect(warningBadge.text()).toBe("Warning");
    expect(warningBadge.classes()).toContain("status-due_soon");

    const criticalBadge = rows[1].find(".status-badge");
    expect(criticalBadge.text()).toBe("Critical");
    expect(criticalBadge.classes()).toContain("status-overdue");

    expect(rows[2].find(".status-badge").exists()).toBe(false);
  });

  it("entering edit mode pre-fills the warranty/replacement/residual fields", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({
        warranty_expiry_date: "2027-06-01",
        replacement_value: "1200.00",
        residual_value: "50.00",
      }),
    ]);

    await wrapper.find("tbody button").trigger("click"); // Edit

    const inputs = formInputs(wrapper);
    expect(inputs[6].element.value).toBe("2027-06-01");
    expect(inputs[7].element.value).toBe("1200.00");
    expect(inputs[8].element.value).toBe("50.00");
  });

  it("entering edit mode pre-fills category, status, location and parent", async () => {
    const wrapper = await mountWithAssets(
      [
        sampleAsset({ id: 1, name: "Car", category: "vehicle", status: "in_maintenance", location_id: 5 }),
        sampleAsset({ id: 2, name: "Tire set", parent_id: 1 }),
      ],
      [{ id: 5, name: "Garage" }]
    );

    await wrapper.findAll("tbody button")[2].trigger("click"); // Edit the second row (id 2, "Tire set")

    const selects = formSelects(wrapper);
    expect(selects[0].element.value).toBe("appliance");
    expect(selects[3].element.value).toBe("1");
  });

  it("lists assets showing purchase info, falling back to '—'", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({
        purchase_value: "3499.9",
        purchase_date: "2024-03-15",
        useful_life_months: 120,
      }),
      sampleAsset({ id: 2, name: "Rug" }),
    ]);

    const rows = wrapper.findAll("tbody tr");
    expect(rows[0].text()).toContain("3499.90");
    expect(rows[0].text()).toContain("2024-03-15");
    expect(rows[0].text()).toContain("120mo");
    expect(rows[1].text()).toContain("—");
  });

  it("entering edit mode pre-fills the purchase fields", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({
        purchase_value: "3499.9",
        purchase_date: "2024-03-15",
        useful_life_months: 120,
      }),
    ]);

    await wrapper.find("tbody button").trigger("click"); // Edit

    const inputs = formInputs(wrapper);
    expect(inputs[3].element.value).toBe("3499.9");
    expect(inputs[4].element.value).toBe("2024-03-15");
    expect(inputs[5].element.value).toBe("120");
  });

  it("entering edit mode pre-fills the form and shows the current manual", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({ instruction_manual_original_name: "manual.pdf" }),
    ]);

    await wrapper.find("tbody button").trigger("click"); // Edit is the first button in the row

    const inputs = formInputs(wrapper);
    expect(inputs[0].element.value).toBe("Washing Machine");
    expect(inputs[1].element.value).toBe("Consul");
    expect(inputs[2].element.value).toBe("Facilite");
    expect(wrapper.text()).toContain("manual.pdf");
    expect(wrapper.text()).toContain("Edit asset");
  });

  it("saving while editing calls PUT, not POST", async () => {
    const wrapper = await mountWithAssets([sampleAsset()]);
    api.put.mockResolvedValue({});

    await wrapper.find("tbody button").trigger("click"); // Edit
    await formInputs(wrapper)[0].setValue("Washing Machine XL");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.put).toHaveBeenCalledWith("/assets/1", {
      ...basePayload,
      name: "Washing Machine XL",
      brand: "Consul",
      model: "Facilite",
      description: "Front load",
    });
    expect(api.post).not.toHaveBeenCalled();
  });

  it("removing a manual calls the delete endpoint and reloads", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({ instruction_manual_original_name: "manual.pdf" }),
    ]);
    api.del.mockResolvedValue({});

    await wrapper.find("tbody button").trigger("click"); // Edit
    await wrapper.find("button.danger").trigger("click"); // Remove (instruction manual)
    await flushPromises();

    expect(api.del).toHaveBeenCalledWith("/assets/1/manuals/instruction");
  });

  it("deletes an asset after confirmation, and reloads", async () => {
    const wrapper = await mountWithAssets([sampleAsset()]);
    api.del.mockResolvedValue(null);

    const deleteButton = wrapper.findAll("tbody button").find((b) => b.text() === "Delete");
    await deleteButton.trigger("click");
    await flushPromises();

    expect(window.confirm).toHaveBeenCalled();
    expect(api.del).toHaveBeenCalledWith("/assets/1");
  });

  it("does not delete when the confirmation is declined", async () => {
    window.confirm = vi.fn(() => false);
    const wrapper = await mountWithAssets([sampleAsset()]);

    const deleteButton = wrapper.findAll("tbody button").find((b) => b.text() === "Delete");
    await deleteButton.trigger("click");
    await flushPromises();

    expect(api.del).not.toHaveBeenCalled();
  });

  it("shows an error banner when creating fails", async () => {
    const wrapper = await mountWithAssets([]);
    api.post.mockRejectedValue(new Error("Name already exists"));

    await formInputs(wrapper)[0].setValue("Rug");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(wrapper.find(".error-banner").text()).toBe("Name already exists");
  });
});
