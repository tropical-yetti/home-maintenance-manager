import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

function mockResponse({ ok = true, status = 200, json = async () => ({}) } = {}) {
  return { ok, status, json };
}

describe("api client", () => {
  let fetchMock;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    vi.resetModules();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it("defaults the API base to the page's own host on port 8000", async () => {
    fetchMock.mockResolvedValue(mockResponse({ json: async () => [] }));
    const { api } = await import("../src/api/client.js");

    await api.get("/forecast");

    expect(fetchMock.mock.calls[0][0]).toBe(
      `${window.location.protocol}//${window.location.hostname}:8000/api/forecast`
    );
  });

  it("uses VITE_API_BASE_URL when set, instead of the page host", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://example.test/api");
    fetchMock.mockResolvedValue(mockResponse({ json: async () => [] }));
    const { api } = await import("../src/api/client.js");

    await api.get("/forecast");

    expect(fetchMock.mock.calls[0][0]).toBe("https://example.test/api/forecast");
  });

  it("sends GET requests with a JSON content-type header and parses the response", async () => {
    fetchMock.mockResolvedValue(mockResponse({ json: async () => [{ id: 1 }] }));
    const { api } = await import("../src/api/client.js");

    const result = await api.get("/appliances");

    expect(result).toEqual([{ id: 1 }]);
    const [, options] = fetchMock.mock.calls[0];
    expect(options.headers["Content-Type"]).toBe("application/json");
    expect(options.method).toBeUndefined();
  });

  it("sends POST requests with a JSON-serialized body", async () => {
    fetchMock.mockResolvedValue(mockResponse({ json: async () => ({ id: 1 }) }));
    const { api } = await import("../src/api/client.js");

    await api.post("/appliances", { name: "Fridge" });

    const [, options] = fetchMock.mock.calls[0];
    expect(options.method).toBe("POST");
    expect(options.body).toBe(JSON.stringify({ name: "Fridge" }));
  });

  it("sends PUT requests with a JSON-serialized body", async () => {
    fetchMock.mockResolvedValue(mockResponse({ json: async () => ({ id: 1 }) }));
    const { api } = await import("../src/api/client.js");

    await api.put("/appliances/1", { name: "Fridge" });

    const [, options] = fetchMock.mock.calls[0];
    expect(options.method).toBe("PUT");
    expect(options.body).toBe(JSON.stringify({ name: "Fridge" }));
  });

  it("sends DELETE requests and returns null for a 204 response", async () => {
    fetchMock.mockResolvedValue(
      mockResponse({
        status: 204,
        json: async () => {
          throw new Error("json() should not be called for a 204 response");
        },
      })
    );
    const { api } = await import("../src/api/client.js");

    const result = await api.del("/appliances/1");

    const [, options] = fetchMock.mock.calls[0];
    expect(options.method).toBe("DELETE");
    expect(result).toBeNull();
  });

  it("throws using the server's detail message on a non-ok response", async () => {
    fetchMock.mockResolvedValue(
      mockResponse({ ok: false, status: 404, json: async () => ({ detail: "Not found" }) })
    );
    const { api } = await import("../src/api/client.js");

    await expect(api.get("/appliances/999")).rejects.toThrow("Not found");
  });

  it("falls back to a generic message when the error response has no JSON body", async () => {
    fetchMock.mockResolvedValue(
      mockResponse({
        ok: false,
        status: 500,
        json: async () => {
          throw new Error("not json");
        },
      })
    );
    const { api } = await import("../src/api/client.js");

    await expect(api.get("/appliances")).rejects.toThrow("Request failed: 500");
  });

  it("uploads a file as multipart form data without setting Content-Type manually", async () => {
    fetchMock.mockResolvedValue(mockResponse({ json: async () => ({ ok: true }) }));
    const { api } = await import("../src/api/client.js");
    const file = new File(["pdf-bytes"], "manual.pdf", { type: "application/pdf" });

    await api.upload("/appliances/1/manuals/instruction", file);

    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toContain("/appliances/1/manuals/instruction");
    expect(options.method).toBe("POST");
    expect(options.headers).toBeUndefined();
    expect(options.body).toBeInstanceOf(FormData);
    expect(options.body.get("file")).toBe(file);
  });

  it("builds a direct URL via api.url() for <a href> links", async () => {
    const { api } = await import("../src/api/client.js");

    expect(api.url("/appliances/1/manuals/instruction")).toBe(
      `${window.location.protocol}//${window.location.hostname}:8000/api/appliances/1/manuals/instruction`
    );
  });
});
