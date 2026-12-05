import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";

const mockForecast = ref([]);
const mockLoadForecast = vi.fn();

vi.mock("../src/composables/useForecast.js", () => ({
  useForecast: () => ({ forecast: mockForecast, loadForecast: mockLoadForecast }),
}));

vi.mock("../src/api/client.js", () => ({
  api: { post: vi.fn() },
}));

import { api } from "../src/api/client.js";
import ForecastPage from "../src/pages/ForecastPage.vue";

function sampleForecast() {
  return [
    {
      id: 1,
      asset_id: 10,
      asset_name: "Washing Machine",
      name: "Filter cleaning",
      interval_months: 6,
      last_performed_at: "2024-01-01",
      next_due_at: "2024-07-01",
      status: "overdue",
    },
    {
      id: 2,
      asset_name: "Air Conditioner",
      name: "Filter replacement",
      interval_months: 3,
      last_performed_at: null,
      next_due_at: null,
      status: "unscheduled",
    },
    {
      id: 3,
      asset_name: "Fridge",
      name: "Coil cleaning",
      interval_months: 12,
      last_performed_at: "2024-06-01",
      next_due_at: "2025-06-01",
      status: "ok",
    },
  ];
}

// Cards aren't in a fixed order (the toolbar's sort control can reorder them), so
// tests look a card up by its maintenance item name rather than assuming a position.
function cardByName(wrapper, name) {
  return wrapper.findAll(".forecast-card").find((c) => c.find("h3").text() === name);
}

function statValue(wrapper, label) {
  const card = wrapper.findAll(".stat-card").find((c) => c.text().includes(label));
  return card.find(".stat-value").text();
}

describe("ForecastPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockForecast.value = sampleForecast();
  });

  it("shows an empty state when there are no forecast items", () => {
    mockForecast.value = [];

    const wrapper = mount(ForecastPage);

    expect(wrapper.text()).toContain("No maintenance items registered yet.");
  });

  it("renders one card per item with a status badge", () => {
    const wrapper = mount(ForecastPage);

    const cards = wrapper.findAll(".forecast-card");
    expect(cards).toHaveLength(3);
    expect(cardByName(wrapper, "Filter cleaning").find(".status-badge").text()).toBe("Overdue");
    expect(cardByName(wrapper, "Filter replacement").find(".status-badge").text()).toBe("Unscheduled");
    expect(cardByName(wrapper, "Coil cleaning").find(".status-badge").text()).toBe("OK");
  });

  it("shows the overdue and due-soon counts in the stat strip", () => {
    const wrapper = mount(ForecastPage);

    expect(statValue(wrapper, "Overdue")).toBe("1");
    expect(statValue(wrapper, "Due soon")).toBe("0");
  });

  it("shows a low-stock supply warning and counts it in the stat strip", () => {
    mockForecast.value = [
      {
        ...sampleForecast()[2],
        missing_supplies: [{ supply_id: 1, name: "Gasket", quantity_in_stock: 1, default_quantity: 2 }],
      },
    ];

    const wrapper = mount(ForecastPage);

    expect(statValue(wrapper, "Low-stock supplies")).toBe("1");
    expect(cardByName(wrapper, "Coil cleaning").text()).toContain("Gasket (1/2)");
  });

  it("shows no supply warning when nothing is missing", () => {
    const wrapper = mount(ForecastPage);

    expect(cardByName(wrapper, "Coil cleaning").find(".supply-warning").exists()).toBe(false);
  });

  it("shows meter interval and next-due-meter alongside time-based ones", () => {
    mockForecast.value = [
      {
        id: 4,
        asset_name: "Car",
        name: "Oil change",
        interval_months: null,
        interval_meter: 10000,
        last_performed_at: null,
        next_due_at: null,
        next_due_meter: 20000,
        status: "ok",
      },
    ];

    const wrapper = mount(ForecastPage);
    const card = cardByName(wrapper, "Oil change");

    expect(card.text()).toContain("10000 meter");
    expect(card.text()).toContain("20000");
  });

  it("filters the card list by status chip", async () => {
    const wrapper = mount(ForecastPage);

    const overdueChip = wrapper.findAll(".filter-chip").find((c) => c.text().startsWith("Overdue"));
    await overdueChip.trigger("click");

    const names = wrapper.findAll(".forecast-card h3").map((h) => h.text());
    expect(names).toEqual(["Filter cleaning"]);
    expect(overdueChip.attributes("aria-pressed")).toBe("true");
  });

  it("shows a 'no match' message when a filter matches nothing", async () => {
    mockForecast.value = [sampleForecast()[2]]; // only the "ok" item

    const wrapper = mount(ForecastPage);
    const overdueChip = wrapper.findAll(".filter-chip").find((c) => c.text().startsWith("Overdue"));
    await overdueChip.trigger("click");

    expect(wrapper.text()).toContain("No maintenance items match your filters.");
  });

  it("sorts by asset name ascending then descending", async () => {
    const wrapper = mount(ForecastPage);

    await wrapper.find("#forecast-sort").setValue("asset_name");
    expect(wrapper.findAll(".forecast-card h3").map((h) => h.text())).toEqual([
      "Filter replacement", // Air Conditioner
      "Coil cleaning", // Fridge
      "Filter cleaning", // Washing Machine
    ]);

    await wrapper.find(".sort-direction-toggle").trigger("click");
    expect(wrapper.findAll(".forecast-card h3").map((h) => h.text())).toEqual([
      "Filter cleaning", // Washing Machine
      "Coil cleaning", // Fridge
      "Filter replacement", // Air Conditioner
    ]);
  });

  it("sorts items with no due date last, in both directions, defaulting to next due ascending", async () => {
    const wrapper = mount(ForecastPage);

    let names = wrapper.findAll(".forecast-card h3").map((h) => h.text());
    expect(names.at(-1)).toBe("Filter replacement"); // no next_due_at

    await wrapper.find(".sort-direction-toggle").trigger("click"); // desc
    names = wrapper.findAll(".forecast-card h3").map((h) => h.text());
    expect(names.at(-1)).toBe("Filter replacement");
  });

  it("logs a completion with the chosen date and reloads the forecast", async () => {
    api.post.mockResolvedValue({});
    const wrapper = mount(ForecastPage);
    const card = cardByName(wrapper, "Filter cleaning");

    await card.find('input[type="date"]').setValue("2026-01-15");
    await card.find("button.primary").trigger("click");
    await flushPromises();

    expect(api.post).toHaveBeenCalledWith("/work-orders", {
      asset_id: 10,
      maintenance_plan_id: 1,
      work_type: "preventive",
      performed_at: "2026-01-15",
      description: "Filter cleaning",
    });
    expect(mockLoadForecast).toHaveBeenCalled();
  });

  it("shows an error banner if logging a completion fails", async () => {
    api.post.mockRejectedValue(new Error("Something broke"));
    const wrapper = mount(ForecastPage);
    const card = cardByName(wrapper, "Filter cleaning");

    await card.find("button.primary").trigger("click");
    await flushPromises();

    expect(wrapper.find(".error-banner").text()).toBe("Something broke");
  });
});
