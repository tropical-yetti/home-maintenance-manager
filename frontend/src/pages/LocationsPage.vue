<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { api } from "../api/client.js";

const emptyForm = {
  name: "",
  parent_location_id: "",
};

const locations = ref([]);
const assets = ref([]);
const form = reactive({ ...emptyForm });
const editingId = ref(null);
const error = ref(null);
// Controls the slide-over drawer (PLAN.md §6, Fase 5) — same convention as the
// other redesigned pages.
const showForm = ref(false);

function load() {
  api
    .get("/locations")
    .then((data) => {
      locations.value = data;
    })
    .catch((e) => {
      error.value = e.message;
    });
  api.get("/assets").then((data) => (assets.value = data));
}

onMounted(load);

// A location can't be its own parent — offer every other location as a candidate.
const parentCandidates = computed(() =>
  locations.value.filter((l) => l.id !== editingId.value)
);

function resetForm() {
  Object.assign(form, emptyForm);
  editingId.value = null;
}

function openNewForm() {
  resetForm();
  showForm.value = true;
}

function closeForm() {
  resetForm();
  showForm.value = false;
}

async function handleSubmit() {
  error.value = null;
  const payload = {
    name: form.name,
    parent_location_id: form.parent_location_id === "" ? null : Number(form.parent_location_id),
  };
  try {
    if (editingId.value) {
      await api.put(`/locations/${editingId.value}`, payload);
    } else {
      await api.post("/locations", payload);
    }
    closeForm();
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function handleEdit(location) {
  showForm.value = true;
  editingId.value = location.id;
  form.name = location.name;
  form.parent_location_id =
    location.parent_location_id != null ? String(location.parent_location_id) : "";
}

async function handleDelete(id) {
  if (!confirm("Delete this location? Its sub-locations and assets will be detached, not deleted."))
    return;
  error.value = null;
  try {
    await api.del(`/locations/${id}`);
    load();
  } catch (err) {
    error.value = err.message;
  }
}

const topLevelZones = computed(() => locations.value.filter((l) => l.parent_location_id == null));

function childrenOf(locationId) {
  return locations.value.filter((l) => l.parent_location_id === locationId);
}

// Flattens every descendant under a zone (not just direct children) with a nesting
// depth, so a location tree deeper than the DS mockup's two levels still renders
// in full rather than silently dropping grandchildren.
function descendantsOf(zone) {
  const result = [];
  function walk(parentId, depth) {
    for (const loc of childrenOf(parentId)) {
      result.push({ location: loc, depth });
      walk(loc.id, depth + 1);
    }
  }
  walk(zone.id, 0);
  return result;
}

function childCountLabel(zone) {
  const count = childrenOf(zone.id).length;
  return count === 1 ? "1 room" : `${count} rooms`;
}

function assetCount(locationId) {
  return assets.value.filter((a) => a.location_id === locationId).length;
}

const assignedAssetCount = computed(() => assets.value.filter((a) => a.location_id != null).length);
// The DS mockup's "100% mapped" caption is static design copy, not real data — this
// app computes the actual share of assets that have a location assigned.
const mappedPct = computed(() =>
  assets.value.length === 0 ? 0 : Math.round((100 * assignedAssetCount.value) / assets.value.length)
);
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <section class="page-header">
      <div>
        <h1>Home Locations</h1>
        <p class="muted">Organize rooms, floors, and outdoor zones so every asset has a clear home.</p>
      </div>
      <button type="button" class="primary" @click="openNewForm">
        <span class="material-symbols-outlined" aria-hidden="true">add</span>
        Add location
      </button>
    </section>

    <section class="stat-strip" aria-label="Locations summary">
      <article class="stat-card">
        <header>
          <span>Top-level zones</span>
          <span class="material-symbols-outlined" aria-hidden="true">layers</span>
        </header>
        <div class="stat-value">{{ topLevelZones.length }}</div>
      </article>
      <article class="stat-card">
        <header>
          <span>Rooms &amp; spots</span>
          <span class="material-symbols-outlined" aria-hidden="true">meeting_room</span>
        </header>
        <div class="stat-value">{{ locations.length - topLevelZones.length }}</div>
      </article>
      <article class="stat-card">
        <header>
          <span>Assigned assets</span>
          <span class="material-symbols-outlined" aria-hidden="true">inventory_2</span>
        </header>
        <div class="stat-value">{{ assignedAssetCount }}</div>
        <p class="muted">{{ mappedPct }}% mapped</p>
      </article>
    </section>

    <div class="card">
      <h2>Locations</h2>
      <p v-if="locations.length === 0" class="muted">No locations yet.</p>
      <div v-else class="asset-grid">
        <article v-for="zone in topLevelZones" :key="zone.id" class="location-card">
          <header class="location-card-header">
            <div>
              <h2>{{ zone.name }}</h2>
              <p class="muted">Top-level zone</p>
            </div>
            <div class="location-card-header-actions">
              <span class="badge-neutral">{{ childCountLabel(zone) }}</span>
              <div class="card-actions">
                <button type="button" class="pill" @click="handleEdit(zone)">Edit</button>
                <button
                  type="button"
                  class="icon-button danger"
                  :aria-label="`Delete ${zone.name}`"
                  :title="`Delete ${zone.name}`"
                  @click="handleDelete(zone.id)"
                >
                  <span class="material-symbols-outlined" aria-hidden="true">delete</span>
                </button>
              </div>
            </div>
          </header>
          <ul class="location-list">
            <li
              v-for="item in descendantsOf(zone)"
              :key="item.location.id"
              class="location-list-item"
              :style="{ paddingLeft: `${0.75 + item.depth * 1.25}rem` }"
            >
              <span>{{ item.location.name }}</span>
              <span class="location-list-item-trailing">
                <span class="muted">{{ assetCount(item.location.id) }} asset(s)</span>
                <div class="card-actions">
                  <button type="button" class="pill" @click="handleEdit(item.location)">Edit</button>
                  <button
                    type="button"
                    class="icon-button danger"
                    :aria-label="`Delete ${item.location.name}`"
                    :title="`Delete ${item.location.name}`"
                    @click="handleDelete(item.location.id)"
                  >
                    <span class="material-symbols-outlined" aria-hidden="true">delete</span>
                  </button>
                </div>
              </span>
            </li>
            <li v-if="descendantsOf(zone).length === 0" class="muted">No rooms yet.</li>
          </ul>
        </article>
      </div>
    </div>

    <div v-if="showForm" class="form-drawer-overlay" @click="closeForm">
      <div class="form-drawer open" @click.stop>
        <div class="form-drawer-header">
          <h2>{{ editingId ? "Edit location" : "New location" }}</h2>
          <button type="button" class="form-drawer-close" aria-label="Close" @click="closeForm">
            <span class="material-symbols-outlined" aria-hidden="true">close</span>
          </button>
        </div>
        <div class="form-drawer-body">
          <form @submit.prevent="handleSubmit">
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Name *</label>
              <input v-model="form.name" placeholder="e.g. Kitchen, Garage" required />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Parent location (optional)</label>
              <select v-model="form.parent_location_id">
                <option value="">No parent (top-level)</option>
                <option v-for="l in parentCandidates" :key="l.id" :value="String(l.id)">
                  {{ l.name }}
                </option>
              </select>
            </div>
            <div class="form-actions">
              <button type="submit" class="primary">
                {{ editingId ? "Save changes" : "Add location" }}
              </button>
              <button type="button" @click="closeForm">Cancel</button>
            </div>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>
