import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/api/client.js", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn() },
}));

import { api } from "../src/api/client.js";
import ServiceProvidersPage from "../src/pages/ServiceProvidersPage.vue";

function sampleProvider(overrides = {}) {
  return {
    id: 1,
    name: "João's Repairs",
    specialty: "Refrigeration",
    phone: "555-1234",
    email: "joao@example.com",
    notes: null,
    created_at: "2026-01-01T00:00:00",
    ...overrides,
  };
}

function formInputs(wrapper) {
  return wrapper.find("form").findAll("input");
}

// Cards aren't looked up by position — find by the provider's own name.
function cardByName(wrapper, name) {
  return wrapper.findAll(".plan-card").find((c) => c.find("h3").text() === name);
}

// The form only renders once the drawer is open — either via the "+ Add
// service provider" button or by editing an existing card.
async function openNewProviderForm(wrapper) {
  await wrapper.find(".page-header button").trigger("click");
}

async function mountWithData(providers = [], workOrders = []) {
  api.get.mockImplementation((path) => {
    if (path === "/service-providers") return Promise.resolve(providers);
    return Promise.resolve(workOrders);
  });
  const wrapper = mount(ServiceProvidersPage);
  await flushPromises();
  return wrapper;
}

describe("ServiceProvidersPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.confirm = vi.fn(() => true);
  });

  it("shows an empty state when there are no service providers", async () => {
    const wrapper = await mountWithData([]);

    expect(wrapper.text()).toContain("No service providers yet.");
  });

  it("lists service providers, omitting missing optional fields", async () => {
    const wrapper = await mountWithData([
      sampleProvider(),
      sampleProvider({ id: 2, name: "Handyman", specialty: null, phone: null, email: null }),
    ]);

    const first = cardByName(wrapper, "João's Repairs");
    expect(first.text()).toContain("Refrigeration");
    expect(first.text()).toContain("555-1234");

    const second = cardByName(wrapper, "Handyman");
    expect(second.text()).toContain("No contact info");
  });

  it("shows a real job count badge, or 'On call' when there are none", async () => {
    const wrapper = await mountWithData(
      [sampleProvider(), sampleProvider({ id: 2, name: "Handyman" })],
      [
        { id: 1, provider_id: 1 },
        { id: 2, provider_id: 1 },
      ]
    );

    expect(cardByName(wrapper, "João's Repairs").find(".badge-neutral").text()).toBe("2 jobs");
    expect(cardByName(wrapper, "Handyman").find(".badge-neutral").text()).toBe("On call");
  });

  it("creates a provider, nulling empty optional fields", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});
    await openNewProviderForm(wrapper);

    await formInputs(wrapper)[0].setValue("João's Repairs");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/service-providers", {
      name: "João's Repairs",
      specialty: null,
      phone: null,
      email: null,
      notes: null,
    });
  });

  it("creates a provider with every field filled in", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockResolvedValue({});
    await openNewProviderForm(wrapper);

    const inputs = formInputs(wrapper);
    await inputs[0].setValue("João's Repairs");
    await inputs[1].setValue("Refrigeration");
    await inputs[2].setValue("555-1234");
    await inputs[3].setValue("joao@example.com");
    await wrapper.find("textarea").setValue("Reliable, same-day service");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/service-providers", {
      name: "João's Repairs",
      specialty: "Refrigeration",
      phone: "555-1234",
      email: "joao@example.com",
      notes: "Reliable, same-day service",
    });
  });

  it("entering edit mode pre-fills every field", async () => {
    const wrapper = await mountWithData([sampleProvider()]);

    await cardByName(wrapper, "João's Repairs")
      .findAll("button")
      .find((b) => b.text() === "Edit")
      .trigger("click");

    const inputs = formInputs(wrapper);
    expect(inputs[0].element.value).toBe("João's Repairs");
    expect(inputs[1].element.value).toBe("Refrigeration");
    expect(inputs[2].element.value).toBe("555-1234");
    expect(inputs[3].element.value).toBe("joao@example.com");
  });

  it("saving while editing calls PUT with the edited values", async () => {
    const wrapper = await mountWithData([sampleProvider()]);
    api.put.mockResolvedValue({});

    await cardByName(wrapper, "João's Repairs")
      .findAll("button")
      .find((b) => b.text() === "Edit")
      .trigger("click");
    await formInputs(wrapper)[0].setValue("João's Repairs LLC");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(api.put).toHaveBeenCalledWith(
      "/service-providers/1",
      expect.objectContaining({ name: "João's Repairs LLC" })
    );
  });

  it("deletes a provider after confirmation", async () => {
    const wrapper = await mountWithData([sampleProvider()]);
    api.del.mockResolvedValue(null);

    const deleteButton = cardByName(wrapper, "João's Repairs")
      .findAll("button")
      .find((b) => b.attributes("aria-label")?.startsWith("Delete "));
    await deleteButton.trigger("click");
    await flushPromises();

    expect(api.del).toHaveBeenCalledWith("/service-providers/1");
  });

  it("shows an error banner when the create request fails", async () => {
    const wrapper = await mountWithData([]);
    api.post.mockRejectedValue(new Error("Name already exists"));
    await openNewProviderForm(wrapper);

    await formInputs(wrapper)[0].setValue("João's Repairs");
    await wrapper.find("form").trigger("submit.prevent");
    await flushPromises();

    expect(wrapper.find(".error-banner").text()).toBe("Name already exists");
  });
});
