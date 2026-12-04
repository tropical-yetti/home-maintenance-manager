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
      { path: "/budget", component: Stub },
      { path: "/annual-review", component: Stub },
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

  it("renders separate top, drawer, and bottom nav containers, each with every link", async () => {
    const router = testRouter();
    const wrapper = mount(App, { global: { plugins: [router] } });
    await router.isReady();

    expect(wrapper.find(".top-nav").findAll(".nav-link")).toHaveLength(9);
    expect(wrapper.find(".drawer").findAll(".nav-link")).toHaveLength(9);
    expect(wrapper.find(".bottom-nav").findAll(".nav-link")).toHaveLength(9);
  });

  it("the drawer starts closed, opens on toggle, and closes on overlay click", async () => {
    const router = testRouter();
    const wrapper = mount(App, { global: { plugins: [router] } });
    await router.isReady();

    expect(wrapper.find(".drawer").classes()).not.toContain("open");
    expect(wrapper.find(".drawer-overlay").exists()).toBe(false);

    await wrapper.find(".drawer-toggle").trigger("click");
    expect(wrapper.find(".drawer").classes()).toContain("open");
    expect(wrapper.find(".drawer-overlay").exists()).toBe(true);

    await wrapper.find(".drawer-overlay").trigger("click");
    expect(wrapper.find(".drawer").classes()).not.toContain("open");
    expect(wrapper.find(".drawer-overlay").exists()).toBe(false);
  });

  it("closes the drawer after navigating via one of its links", async () => {
    const router = testRouter();
    const wrapper = mount(App, { global: { plugins: [router] } });
    await router.isReady();

    await wrapper.find(".drawer-toggle").trigger("click");
    expect(wrapper.find(".drawer").classes()).toContain("open");

    await wrapper.find(".drawer").findAll(".nav-link")[1].trigger("click");

    expect(wrapper.find(".drawer").classes()).not.toContain("open");
  });
});
