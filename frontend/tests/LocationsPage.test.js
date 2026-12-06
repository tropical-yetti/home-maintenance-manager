import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/api/client.js", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn() },
}));

import { api } from "../src/api/client.js";
import LocationsPage from "../src/pages/LocationsPage.vue";

function sampleLocation(overrides = {}) {
  return {
    id: 1,
    name: "Backyard",
    parent_location_id: null,
    created_at: "2026-01-01T00:00:00",
    ...overrides,
  };
}

function formInputs(wrapper) {
  return wrapper.find("form").findAll("input");
}

// Zone cards aren't looked up by position — find by the zone's own name.
function zoneCard(wrapper, name) {
  return wrapper.findAll(".location-card").find((c) => c.find("h2").text() === name);
}

// The form only renders once the drawer is open — either via the "+ Add
// location" button or by editing an existing zone/room.
async function openNewLocationForm(wrapper) {
  await wrapper.find(".page-header button").trigger("click");
}

async function mountWithData(locations = [], assets = []) {
  api.get.mockImplementation((path) => {
    if (path === "/locations") return Promise.resolve(locations);
    return Promise.resolve(assets);
  });
  const wrapper = mount(LocationsPage);
  await flushPromises();
  return wrapper;
}

describe("LocationsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.confirm = vi.fn(() => true);
  });

  it("shows an empty state when there are no locations", async () => {
    const wrapper = await mountWithData([]);

    expect(wrapper.text()).toContain("No locations yet.");
  });

  it("renders one card per top-level zone, listing its nested rooms with asset counts", async () => {
    const wrapper = await mountWithData(
      [
        sampleLocation({ id: 1, name: "Main Floor", parent_location_id: null }),
        sampleLocation({ id: 2, name: "Kitchen", parent_location_id: 1 }),
        sampleLocation({ id: 3, name: "Exterior", parent_location_id: null }),
      ],
      [{ id: 100, location_id: 2 }]
    );

    expect(wrapper.findAll(".location-card")).toHaveLength(2);

    const mainFloor = zoneCard(wrapper, "Main Floor");
    expect(mainFloor.text()).toContain("Kitchen");
    expect(mainFloor.text()).toContain("1 asset(s)");
    expect(mainFloor.text()).toContain("1 room");

    const exterior = zoneCard(wrapper, "Exterior");
    expect(exterior.text()).toContain("No rooms yet.");
    expect(exterior.text()).toContain("0 rooms");
  });

  it("flattens deeper nesting (grandchildren) into the same zone card, indented", async () => {
    const wrapper = await mountWithData([
      sampleLocation({ id: 1, name: "Main Floor", parent_location_id: null }),
      sampleLocation({ id: 2, name: "Pantry", parent_location_id: 1 }),
      sampleLocation({ id: 3, name: "Top Shelf", parent_location_id: 2 }),
    ]);

    const mainFloor = zoneCard(wrapper, "Main Floor");
    const items = mainFloor.findAll(".location-list-item");
    expect(items.map((i) => i.text())).toEqual([
      expect.stringContaining("Pantry"),
      expect.stringContaining("Top Shelf"),
    ]);
  });

  it("shows the stat strip: top-level zones, rooms, and assigned assets with mapped %", async () => {
    const wrapper = await mountWithData(
      [
        sampleLocation({ id: 1, name: "Main Floor", parent_location_id: null }),
        sampleLocation({ id: 2, name: "Kitchen", parent_location_id: 1 }),
      ],
      [{ id: 100, location_id: 2 }, { id: 101, location_id: null }]
    );

    const statValue = (label) =>
      wrapper.findAll(".stat-card").find((c) => c.text().includes(label)).find(".stat-value").text();

    expect(statValue("Top-level zones")).toBe("1");
    expect(statValue("Rooms")).toBe("1");
    expect(statValue("Assigned assets")).toBe("1");
    expect(wrapper.text()).toContain("50% mapped");
  });

  it("creates a location with no parent", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});
    await openNewLocationForm(wrapper);

    await formInputs(wrapper)[0].setValue("Backyard");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/locations", {
      name: "Backyard",
      parent_location_id: null,
    });
  });

  it("creates a location with a chosen parent", async () => {
    const wrapper = await mountWithData([sampleLocation()]);
    api.post.mockResolvedValue({});
    await openNewLocationForm(wrapper);

    await formInputs(wrapper)[0].setValue("Shed");
    await wrapper.find("form select").setValue("1");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/locations", {
      name: "Shed",
      parent_location_id: 1,
    });
  });

  it("offers every other location as a parent candidate, excluding the one being edited", async () => {
    const wrapper = await mountWithData([
      sampleLocation({ id: 1, name: "Backyard" }),
      sampleLocation({ id: 2, name: "Shed", parent_location_id: 1 }),
    ]);

    await zoneCard(wrapper, "Backyard").find("button").trigger("click"); // Edit

    const optionTexts = wrapper
      .find("form select")
      .findAll("option")
      .map((o) => o.text());
    expect(optionTexts).toContain("Shed");
    expect(optionTexts).not.toContain("Backyard");
  });

  it("entering edit mode pre-fills the form", async () => {
    const wrapper = await mountWithData([
      sampleLocation({ id: 1, name: "Backyard" }),
      sampleLocation({ id: 2, name: "Shed", parent_location_id: 1 }),
    ]);

    const shedRow = zoneCard(wrapper, "Backyard").findAll(".location-list-item")[0];
    await shedRow.findAll("button").find((b) => b.text() === "Edit").trigger("click");

    expect(formInputs(wrapper)[0].element.value).toBe("Shed");
    expect(wrapper.find("form select").element.value).toBe("1");
  });

  it("saving while editing calls PUT with the edited values", async () => {
    const wrapper = await mountWithData([sampleLocation()]);
    api.put.mockResolvedValue({});

    await zoneCard(wrapper, "Backyard").find("button").trigger("click"); // Edit
    await formInputs(wrapper)[0].setValue("Backyard (renamed)");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.put).toHaveBeenCalledWith("/locations/1", {
      name: "Backyard (renamed)",
      parent_location_id: null,
    });
  });

  it("deletes a location after confirmation", async () => {
    const wrapper = await mountWithData([sampleLocation()]);
    api.del.mockResolvedValue(null);

    const deleteButton = zoneCard(wrapper, "Backyard")
      .findAll("button")
      .find((b) => b.attributes("aria-label")?.startsWith("Delete "));
    await deleteButton.trigger("click");
    await flushPromises();

    expect(api.del).toHaveBeenCalledWith("/locations/1");
  });

  it("shows an error banner when the create request fails", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockRejectedValue(new Error("Name already exists"));
    await openNewLocationForm(wrapper);

    await formInputs(wrapper)[0].setValue("Backyard");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(wrapper.find(".error-banner").text()).toBe("Name already exists");
  });
});
