import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";
import { ref } from "vue";

const mockForecast = ref([]);
const mockLoadForecast = vi.fn();

vi.mock("../src/composables/useForecast.js", () => ({
  useForecast: () => ({ forecast: mockForecast, loadForecast: mockLoadForecast }),
}));

import App from "../src/App.vue";

const Stub = { template: "<div>stub</div>" };

function testRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", component: Stub },
      { path: "/assets", component: Stub },
      { path: "/maintenance-plans", component: Stub },
      { path: "/supplies", component: Stub },
      { path: "/work-orders", component: Stub },
      { path: "/locations", component: Stub },
      { path: "/service-providers", component: Stub },
    ],
  });
}

describe("App", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockForecast.value = [];
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders a nav link for every page", async () => {
    const router = testRouter();
    const wrapper = mount(App, { global: { plugins: [router] } });
    await router.isReady();

    const text = wrapper.text();
    [
      "Forecast",
      "Assets",
      "Maintenance Plans",
      "Supplies",
      "Work Orders",
      "Locations",
      "Service Providers",
    ].forEach((label) => expect(text).toContain(label));
  });

  it("loads the forecast on mount", async () => {
    const router = testRouter();
    mount(App, { global: { plugins: [router] } });
    await router.isReady();

    expect(mockLoadForecast).toHaveBeenCalled();
  });

  it("shows no badge on the Forecast tab when nothing is overdue or due soon", async () => {
    mockForecast.value = [{ status: "ok" }, { status: "unscheduled" }];
    const router = testRouter();
    const wrapper = mount(App, { global: { plugins: [router] } });
    await router.isReady();
    await flushPromises();

    expect(wrapper.find(".nav-badge").exists()).toBe(false);
  });

  it("shows the overdue+due-soon count as a badge on the Forecast tab", async () => {
    mockForecast.value = [{ status: "overdue" }, { status: "due_soon" }, { status: "ok" }];
    const router = testRouter();
    const wrapper = mount(App, { global: { plugins: [router] } });
    await router.isReady();
    await flushPromises();

    expect(wrapper.find(".nav-badge").text()).toBe("2");
  });
});
