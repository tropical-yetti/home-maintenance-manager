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

async function mountWithData(locations = []) {
  api.get.mockResolvedValue(locations);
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

  it("lists locations, resolving the parent name and falling back to '—'", async () => {
    const wrapper = await mountWithData([
      sampleLocation(),
      sampleLocation({ id: 2, name: "Shed", parent_location_id: 1 }),
    ]);

    const rows = wrapper.findAll("tbody tr");
    expect(rows[0].text()).toContain("—");
    expect(rows[1].text()).toContain("Backyard");
  });

  it("creates a location with no parent", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});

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

    await formInputs(wrapper)[0].setValue("Shed");
    await wrapper.find("select").setValue("1");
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
      sampleLocation({ id: 2, name: "Shed" }),
    ]);

    await wrapper.findAll("tbody button")[0].trigger("click"); // Edit the first row (id 1)

    const optionTexts = wrapper
      .find("select")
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

    await wrapper.findAll("tbody button")[2].trigger("click"); // Edit the second row ("Shed")

    expect(formInputs(wrapper)[0].element.value).toBe("Shed");
    expect(wrapper.find("select").element.value).toBe("1");
  });

  it("saving while editing calls PUT with the edited values", async () => {
    const wrapper = await mountWithData([sampleLocation()]);
    api.put.mockResolvedValue({});

    await wrapper.find("tbody button").trigger("click"); // Edit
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

    const deleteButton = wrapper.findAll("tbody button").find((b) => b.text() === "Delete");
    await deleteButton.trigger("click");
    await flushPromises();

    expect(api.del).toHaveBeenCalledWith("/locations/1");
  });

  it("shows an error banner when the create request fails", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockRejectedValue(new Error("Name already exists"));

    await formInputs(wrapper)[0].setValue("Backyard");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(wrapper.find(".error-banner").text()).toBe("Name already exists");
  });
});
