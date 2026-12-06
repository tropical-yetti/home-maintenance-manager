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

// Cards aren't in a fixed order (the toolbar's sort control can reorder them), so
// tests look a card up by its name rather than assuming a position.
function cardByName(wrapper, name) {
  return wrapper.findAll(".asset-card").find((c) => c.find("h3").text() === name);
}

function editButton(card) {
  return card.findAll("button").find((b) => b.text() === "Edit");
}

function deleteButton(card) {
  return card.findAll("button").find((b) => b.attributes("aria-label")?.startsWith("Delete "));
}

// The form only renders once the drawer is open — either via the "+ Add asset"
// button or by editing an existing card.
async function openNewAssetForm(wrapper) {
  await wrapper.find(".page-header button").trigger("click");
}

function setFileInput(input, file) {
  Object.defineProperty(input.element, "files", { value: [file], configurable: true });
  return input.trigger("change");
}

async function mountWithAssets(assets = [], locations = [], path = "/assets") {
  api.get.mockImplementation((path) =>
    Promise.resolve(path === "/locations" ? locations : assets)
  );
  const router = testRouter();
  router.push(path);
  await router.isReady();
  const wrapper = mount(AssetsPage, { global: { plugins: [router] } });
  await flushPromises();
  wrapper.router = router;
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

    expect(cardByName(wrapper, "Washing Machine").text()).toContain("Consul / Facilite");
    expect(cardByName(wrapper, "Rug").text()).toContain("—");
  });

  it("lists assets showing category/status and location, falling back to '—'", async () => {
    const wrapper = await mountWithAssets(
      [
        sampleAsset({ category: "vehicle", status: "in_maintenance", location_id: 5 }),
        sampleAsset({ id: 2, name: "Rug" }),
      ],
      [{ id: 5, name: "Garage" }]
    );

    const washingMachine = cardByName(wrapper, "Washing Machine");
    expect(washingMachine.text()).toContain("Garage");
    expect(washingMachine.text()).toContain("vehicle");
    expect(washingMachine.text()).toContain("In maintenance");

    const rug = cardByName(wrapper, "Rug");
    expect(rug.text()).toContain("—");
    expect(rug.text()).toContain("appliance");
    expect(rug.text()).toContain("Active");
  });

  it("links each asset card to its almanac page", async () => {
    const wrapper = await mountWithAssets([sampleAsset({ id: 7 })]);

    const link = cardByName(wrapper, "Washing Machine").find("a.pill-link");
    expect(link.text()).toContain("Almanac");
    expect(link.attributes("href")).toBe("/assets/7/almanac");
  });

  it("creates an asset with null for empty optional fields", async () => {
    const wrapper = await mountWithAssets([]);    await openNewAssetForm(wrapper);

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
    const wrapper = await mountWithAssets([existingAsset], [{ id: 5, name: "Garage" }]);    await openNewAssetForm(wrapper);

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

    await editButton(cardByName(wrapper, "Car")).trigger("click");

    const parentSelect = formSelects(wrapper)[3];
    const optionTexts = parentSelect.findAll("option").map((o) => o.text());
    expect(optionTexts).toContain("Tire set");
    expect(optionTexts).not.toContain("Car");
  });

  it("uploads the selected manual after creating the asset", async () => {
    const wrapper = await mountWithAssets([]);    await openNewAssetForm(wrapper);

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
    const wrapper = await mountWithAssets([]);    await openNewAssetForm(wrapper);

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
    const wrapper = await mountWithAssets([]);    await openNewAssetForm(wrapper);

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
    const wrapper = await mountWithAssets([]);    await openNewAssetForm(wrapper);


    expect(wrapper.text()).not.toContain("Current meter reading");
    expect(wrapper.text()).toContain("Track a meter reading");

    await formSelects(wrapper)[0].setValue("vehicle");

    expect(wrapper.text()).toContain("Odometer reading");
    expect(wrapper.text()).not.toContain("Track a meter reading");
  });

  it("reveals the meter fields on demand via the toggle button, for a non-vehicle category", async () => {
    const wrapper = await mountWithAssets([]);    await openNewAssetForm(wrapper);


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

    await editButton(cardByName(wrapper, "Washing Machine")).trigger("click");

    expect(wrapper.text()).toContain("Current meter reading");
    const inputs = formInputs(wrapper);
    expect(inputs[9].element.value).toBe("500");
    expect(inputs[10].element.value).toBe("hours");
  });

  it("creates an asset with warranty/replacement/residual values", async () => {
    const wrapper = await mountWithAssets([]);    await openNewAssetForm(wrapper);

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

  it("shows model, warranty and replacement value on the card", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({ warranty_expiry_date: "2099-06-01", replacement_value: "1200.00" }),
      sampleAsset({ id: 2, name: "Rug", brand: null, model: null }),
    ]);

    const washingMachine = cardByName(wrapper, "Washing Machine").find(".asset-card-body").text();
    expect(washingMachine).toContain("Consul / Facilite");
    expect(washingMachine).toContain("until 2099-06-01");
    expect(washingMachine).toContain("1200.00");

    const rug = cardByName(wrapper, "Rug").find(".asset-card-body").text();
    expect(rug).toContain("—");
    expect(rug).not.toContain("1200.00");
  });

  it("marks an expired warranty as 'Expired'", async () => {
    const wrapper = await mountWithAssets([sampleAsset({ warranty_expiry_date: "2001-01-01" })]);

    expect(cardByName(wrapper, "Washing Machine").find(".asset-card-body").text()).toContain("Expired");
  });

  it("swaps the status badge for 'Expiring soon' on an active asset whose warranty ends within 90 days", async () => {
    const soon = new Date();
    soon.setDate(soon.getDate() + 30);
    const iso = `${soon.getFullYear()}-${String(soon.getMonth() + 1).padStart(2, "0")}-${String(soon.getDate()).padStart(2, "0")}`;
    const wrapper = await mountWithAssets([
      sampleAsset({ warranty_expiry_date: iso }),
      sampleAsset({ id: 2, name: "Rug", warranty_expiry_date: "2099-01-01" }),
    ]);

    const badge = cardByName(wrapper, "Washing Machine").find(".asset-card-header .status-badge");
    expect(badge.text()).toBe("Expiring soon");
    expect(badge.classes()).toContain("status-due_soon");
    expect(cardByName(wrapper, "Washing Machine").find(".text-due-soon").text()).toBe(`until ${iso}`);
    expect(cardByName(wrapper, "Rug").find(".asset-card-header .status-badge").text()).toBe("Active");
  });

  it("shows how many manuals each asset has", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({ instruction_manual_original_name: "a.pdf", service_manual_original_name: "b.pdf" }),
      sampleAsset({ id: 2, name: "Rug" }),
    ]);

    expect(cardByName(wrapper, "Washing Machine").find(".asset-card-manuals").text()).toMatch(/Manuals\s*2$/);
    expect(cardByName(wrapper, "Rug").find(".asset-card-manuals").text()).toMatch(/Manuals\s*0$/);
  });

  it("labels the icon-only Delete button with the asset's name", async () => {
    const wrapper = await mountWithAssets([sampleAsset()]);

    const del = deleteButton(cardByName(wrapper, "Washing Machine"));
    expect(del.attributes("aria-label")).toBe("Delete Washing Machine");
    expect(del.attributes("title")).toBe("Delete Washing Machine");
  });

  it("shows a warning or critical alert badge based on replacement_alert", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({ replacement_alert: "warning" }),
      sampleAsset({ id: 2, name: "Rug", replacement_alert: "critical" }),
      sampleAsset({ id: 3, name: "Lamp" }),
    ]);

    const warningBadge = cardByName(wrapper, "Washing Machine").find(".alert-badge");
    expect(warningBadge.text()).toBe("Warning");
    expect(warningBadge.classes()).toContain("status-due_soon");

    const criticalBadge = cardByName(wrapper, "Rug").find(".alert-badge");
    expect(criticalBadge.text()).toBe("Critical");
    expect(criticalBadge.classes()).toContain("status-overdue");

    expect(cardByName(wrapper, "Lamp").find(".alert-badge").exists()).toBe(false);
  });

  it("entering edit mode pre-fills the warranty/replacement/residual fields", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({
        warranty_expiry_date: "2027-06-01",
        replacement_value: "1200.00",
        residual_value: "50.00",
      }),
    ]);

    await editButton(cardByName(wrapper, "Washing Machine")).trigger("click");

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

    await editButton(cardByName(wrapper, "Tire set")).trigger("click");

    const selects = formSelects(wrapper);
    expect(selects[0].element.value).toBe("appliance");
    expect(selects[3].element.value).toBe("1");
  });

  it("entering edit mode pre-fills the purchase fields", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({
        purchase_value: "3499.9",
        purchase_date: "2024-03-15",
        useful_life_months: 120,
      }),
    ]);

    await editButton(cardByName(wrapper, "Washing Machine")).trigger("click");

    const inputs = formInputs(wrapper);
    expect(inputs[3].element.value).toBe("3499.9");
    expect(inputs[4].element.value).toBe("2024-03-15");
    expect(inputs[5].element.value).toBe("120");
  });

  it("opens the edit drawer for the asset named in ?edit= (the Almanac's Edit handoff)", async () => {
    const wrapper = await mountWithAssets([sampleAsset()], [], "/assets?edit=1");

    expect(wrapper.find(".form-drawer.open").exists()).toBe(true);
    expect(formInputs(wrapper)[0].element.value).toBe("Washing Machine");
    expect(wrapper.router.currentRoute.value.query).toEqual({});
  });

  it("ignores an ?edit= id that matches no asset", async () => {
    const wrapper = await mountWithAssets([sampleAsset()], [], "/assets?edit=99");

    expect(wrapper.find(".form-drawer.open").exists()).toBe(false);
    expect(wrapper.router.currentRoute.value.query).toEqual({});
  });

  it("entering edit mode pre-fills the form and shows the current manual", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({ instruction_manual_original_name: "manual.pdf" }),
    ]);

    await editButton(cardByName(wrapper, "Washing Machine")).trigger("click");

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

    await editButton(cardByName(wrapper, "Washing Machine")).trigger("click");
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

    await editButton(cardByName(wrapper, "Washing Machine")).trigger("click");
    await wrapper.find(".form-drawer button.danger").trigger("click"); // Remove (instruction manual)
    await flushPromises();

    expect(api.del).toHaveBeenCalledWith("/assets/1/manuals/instruction");
  });

  it("deletes an asset after confirmation, and reloads", async () => {
    const wrapper = await mountWithAssets([sampleAsset()]);
    api.del.mockResolvedValue(null);

    await deleteButton(cardByName(wrapper, "Washing Machine")).trigger("click");
    await flushPromises();

    expect(window.confirm).toHaveBeenCalled();
    expect(api.del).toHaveBeenCalledWith("/assets/1");
  });

  it("does not delete when the confirmation is declined", async () => {
    window.confirm = vi.fn(() => false);
    const wrapper = await mountWithAssets([sampleAsset()]);

    await deleteButton(cardByName(wrapper, "Washing Machine")).trigger("click");
    await flushPromises();

    expect(api.del).not.toHaveBeenCalled();
  });

  it("filters the card grid by category chip", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({ category: "vehicle" }),
      sampleAsset({ id: 2, name: "Rug", category: "appliance" }),
    ]);

    const vehicleChip = wrapper.findAll(".filter-chip").find((c) => c.text().startsWith("vehicle"));
    await vehicleChip.trigger("click");

    const names = wrapper.findAll(".asset-card h3").map((h) => h.text());
    expect(names).toEqual(["Washing Machine"]);
    expect(vehicleChip.attributes("aria-pressed")).toBe("true");
  });

  it("filters the card grid by a free-text search query", async () => {
    const wrapper = await mountWithAssets(
      [sampleAsset({ location_id: 5 }), sampleAsset({ id: 2, name: "Rug", brand: null, model: null })],
      [{ id: 5, name: "Garage" }]
    );

    await wrapper.find('input[type="search"]').setValue("garage");

    const names = wrapper.findAll(".asset-card h3").map((h) => h.text());
    expect(names).toEqual(["Washing Machine"]);
  });

  it("shows a 'no match' message, distinct from the zero-assets message, when a filter matches nothing", async () => {
    const wrapper = await mountWithAssets([sampleAsset()]);

    await wrapper.find('input[type="search"]').setValue("nonexistent");

    expect(wrapper.text()).toContain("No assets match your filters.");
    expect(wrapper.text()).not.toContain("No assets yet.");
  });

  it("sorts the card grid by the selected field and direction", async () => {
    const wrapper = await mountWithAssets([
      sampleAsset({ replacement_value: "100.00" }),
      sampleAsset({ id: 2, name: "Rug", replacement_value: "500.00" }),
    ]);

    await wrapper.find("#asset-sort").setValue("replacement_value");

    expect(wrapper.findAll(".asset-card h3").map((h) => h.text())).toEqual(["Washing Machine", "Rug"]);

    await wrapper.find(".sort-direction-toggle").trigger("click");

    expect(wrapper.findAll(".asset-card h3").map((h) => h.text())).toEqual(["Rug", "Washing Machine"]);
  });

  it("the form is hidden until opened, and closes via the close button, Cancel, or the backdrop", async () => {
    const wrapper = await mountWithAssets([]);

    expect(wrapper.find("form").exists()).toBe(false);

    await openNewAssetForm(wrapper);
    expect(wrapper.find("form").exists()).toBe(true);

    await wrapper.find(".form-drawer-close").trigger("click");
    expect(wrapper.find("form").exists()).toBe(false);

    await openNewAssetForm(wrapper);
    await wrapper.find(".form-drawer-overlay").trigger("click");
    expect(wrapper.find("form").exists()).toBe(false);

    await openNewAssetForm(wrapper);
    await wrapper
      .findAll("form button")
      .find((b) => b.text() === "Cancel")
      .trigger("click");
    expect(wrapper.find("form").exists()).toBe(false);
  });

  it("clicking inside the drawer does not close it", async () => {
    const wrapper = await mountWithAssets([]);
    await openNewAssetForm(wrapper);

    await wrapper.find(".form-drawer").trigger("click");

    expect(wrapper.find("form").exists()).toBe(true);
  });

  it("shows the stat strip: active assets across rooms, warranties expiring soon, tracked home value", async () => {
    const isoInDays = (days) => {
      const d = new Date();
      d.setDate(d.getDate() + days);
      return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    };
    const wrapper = await mountWithAssets([
      sampleAsset({ id: 1, location_id: 5, warranty_expiry_date: isoInDays(30), replacement_value: "1000.00" }),
      sampleAsset({ id: 2, name: "Rug", location_id: 5, warranty_expiry_date: isoInDays(200), replacement_value: "250.50" }),
      sampleAsset({ id: 3, name: "Lamp", location_id: 6, warranty_expiry_date: isoInDays(-10) }),
      sampleAsset({ id: 4, name: "Old TV", status: "retired", location_id: 7, warranty_expiry_date: isoInDays(5), replacement_value: "999.00" }),
    ]);

    const stat = (label) => wrapper.findAll(".stat-card").find((c) => c.text().includes(label));

    expect(stat("Active assets").find(".stat-value").text()).toBe("3");
    expect(stat("Active assets").text()).toContain("across 2 room(s)");
    expect(stat("Warranties expiring soon").find(".stat-value").text()).toBe("1");
    expect(stat("Tracked home value").find(".stat-value").text()).toBe("1250.50");
  });

  it("shows an error banner when creating fails", async () => {
    const wrapper = await mountWithAssets([]);    await openNewAssetForm(wrapper);

    api.post.mockRejectedValue(new Error("Name already exists"));

    await formInputs(wrapper)[0].setValue("Rug");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(wrapper.find(".error-banner").text()).toBe("Name already exists");
  });
});
