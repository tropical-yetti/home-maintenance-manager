import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import SortableHeader from "../src/components/SortableHeader.vue";

function renderHeader(props) {
  return mount(SortableHeader, {
    props: { fieldKey: "name", label: "Name", sortKey: null, sortDirection: "asc", ...props },
  });
}

describe("SortableHeader", () => {
  it("renders the label and no arrow when not the active sort column", () => {
    const wrapper = renderHeader({ sortKey: "other" });

    expect(wrapper.text()).toContain("Name");
    expect(wrapper.find(".sort-arrow").exists()).toBe(false);
  });

  it("shows an ascending arrow when it is the active sort column, ascending", () => {
    const wrapper = renderHeader({ sortKey: "name", sortDirection: "asc" });

    expect(wrapper.find(".sort-arrow").text()).toBe("▲");
  });

  it("shows a descending arrow when it is the active sort column, descending", () => {
    const wrapper = renderHeader({ sortKey: "name", sortDirection: "desc" });

    expect(wrapper.find(".sort-arrow").text()).toBe("▼");
  });

  it("emits 'sort' with its fieldKey when clicked", async () => {
    const wrapper = renderHeader({ fieldKey: "appliance_name" });

    await wrapper.find("button").trigger("click");

    expect(wrapper.emitted("sort")).toEqual([["appliance_name"]]);
  });
});
