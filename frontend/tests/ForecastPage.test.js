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

function findSortHeader(wrapper, label) {
  return wrapper.findAll(".sort-header").find((b) => b.text().includes(label));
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

  it("renders one row per item with a near-dot only on overdue/due-soon items", () => {
    const wrapper = mount(ForecastPage);

    const rows = wrapper.findAll("tbody tr");

    expect(rows).toHaveLength(3);
    expect(rows[0].find(".near-dot").exists()).toBe(true); // overdue
    expect(rows[1].find(".near-dot").exists()).toBe(false); // unscheduled
    expect(rows[2].find(".near-dot").exists()).toBe(false); // ok
  });

  it("shows the notification banner with the overdue count", () => {
    const wrapper = mount(ForecastPage);

    expect(wrapper.find(".card").text()).toContain("1");
    expect(wrapper.find(".card").text()).toContain("maintenance item(s) overdue");
  });

  it("shows the due-soon count with a 30-day window label", () => {
    mockForecast.value = [{ ...sampleForecast()[2], status: "due_soon" }];

    const wrapper = mount(ForecastPage);

    expect(wrapper.text()).toContain("due within 30 days");
  });

  it("shows a low-stock supply warning and counts it in the notification banner", () => {
    mockForecast.value = [
      {
        ...sampleForecast()[2],
        missing_supplies: [{ supply_id: 1, name: "Gasket", quantity_in_stock: 1, default_quantity: 2 }],
      },
    ];

    const wrapper = mount(ForecastPage);

    expect(wrapper.text()).toContain("1 maintenance item(s) with a low-stock supply");
    expect(wrapper.find("tbody tr").text()).toContain("Gasket (1/2)");
  });

  it("shows a dash in the supplies column when nothing is missing", () => {
    const wrapper = mount(ForecastPage);

    expect(wrapper.findAll("tbody tr")[2].text()).toContain("—");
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

    expect(wrapper.find("tbody tr").text()).toContain("10000 meter");
    expect(wrapper.find("tbody tr").text()).toContain("20000");
  });

  it("hides the notification banner when nothing is overdue or due soon", () => {
    mockForecast.value = [sampleForecast()[2]]; // only the "ok" item

    const wrapper = mount(ForecastPage);

    expect(wrapper.text()).not.toContain("maintenance item(s) overdue");
  });

  it("sorts by asset name ascending then descending on repeated header clicks", async () => {
    const wrapper = mount(ForecastPage);
    const header = findSortHeader(wrapper, "Asset");

    await header.trigger("click");
    expect(wrapper.findAll("tbody tr td:first-child").map((td) => td.text())).toEqual([
      "Air Conditioner",
      "Fridge",
      "Washing Machine",
    ]);

    await header.trigger("click");
    expect(wrapper.findAll("tbody tr td:first-child").map((td) => td.text())).toEqual([
      "Washing Machine",
      "Fridge",
      "Air Conditioner",
    ]);
  });

  it("sorts items with no date last, in both directions", async () => {
    const wrapper = mount(ForecastPage);
    const header = findSortHeader(wrapper, "Next due");

    await header.trigger("click"); // asc
    let names = wrapper.findAll("tbody tr td:first-child").map((td) => td.text());
    expect(names.at(-1)).toBe("Air Conditioner");

    await header.trigger("click"); // desc
    names = wrapper.findAll("tbody tr td:first-child").map((td) => td.text());
    expect(names.at(-1)).toBe("Air Conditioner");
  });

  it("logs a completion with the chosen date and reloads the forecast", async () => {
    api.post.mockResolvedValue({});
    const wrapper = mount(ForecastPage);
    const firstRow = wrapper.findAll("tbody tr")[0];

    await firstRow.find('input[type="date"]').setValue("2026-01-15");
    await firstRow.find("button.primary").trigger("click");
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
    const firstRow = wrapper.findAll("tbody tr")[0];

    await firstRow.find("button.primary").trigger("click");
    await flushPromises();

    expect(wrapper.find(".error-banner").text()).toBe("Something broke");
  });
});
