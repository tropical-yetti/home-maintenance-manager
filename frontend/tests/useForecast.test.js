import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/api/client.js", () => ({
  api: { get: vi.fn() },
}));

import { api } from "../src/api/client.js";
import { useForecast } from "../src/composables/useForecast.js";

describe("useForecast", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    // Drain the shared singleton's state between tests since it's module-scope.
    const { forecast } = useForecast();
    forecast.value = [];
  });

  it("loadForecast fetches /forecast and stores the result", async () => {
    api.get.mockResolvedValue([{ id: 1, status: "overdue" }]);
    const { forecast, loadForecast } = useForecast();

    await loadForecast();

    expect(api.get).toHaveBeenCalledWith("/forecast");
    expect(forecast.value).toEqual([{ id: 1, status: "overdue" }]);
  });

  it("is a shared singleton: every caller sees the same updates", async () => {
    api.get.mockResolvedValue([{ id: 2, status: "ok" }]);
    const first = useForecast();
    const second = useForecast();

    await first.loadForecast();

    expect(second.forecast.value).toEqual([{ id: 2, status: "ok" }]);
    expect(second.forecast).toBe(first.forecast); // same ref instance
  });

  it("swallows errors and leaves the previous forecast value in place", async () => {
    api.get.mockResolvedValueOnce([{ id: 3, status: "ok" }]);
    const { forecast, loadForecast } = useForecast();
    await loadForecast();

    api.get.mockRejectedValueOnce(new Error("network error"));
    await expect(loadForecast()).resolves.toBeUndefined();

    expect(forecast.value).toEqual([{ id: 3, status: "ok" }]);
  });
});
