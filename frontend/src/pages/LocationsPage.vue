<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { api } from "../api/client.js";

const emptyForm = {
  name: "",
  parent_location_id: "",
};

const locations = ref([]);
const form = reactive({ ...emptyForm });
const editingId = ref(null);
const error = ref(null);

function load() {
  api
    .get("/locations")
    .then((data) => {
      locations.value = data;
    })
    .catch((e) => {
      error.value = e.message;
    });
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
    resetForm();
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function handleEdit(location) {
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

function parentName(location) {
  if (location.parent_location_id == null) return "—";
  return locations.value.find((l) => l.id === location.parent_location_id)?.name || "—";
}
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <div class="card">
      <h2>{{ editingId ? "Edit location" : "New location" }}</h2>
      <form @submit.prevent="handleSubmit">
        <div class="form-grid">
          <div class="field">
            <label>Name *</label>
            <input v-model="form.name" placeholder="e.g. Kitchen, Garage" required />
          </div>
          <div class="field">
            <label>Parent location (optional)</label>
            <select v-model="form.parent_location_id">
              <option value="">No parent (top-level)</option>
              <option v-for="l in parentCandidates" :key="l.id" :value="String(l.id)">
                {{ l.name }}
              </option>
            </select>
          </div>
        </div>
        <div class="form-actions">
          <button type="submit" class="primary">
            {{ editingId ? "Save changes" : "Add location" }}
          </button>
          <button v-if="editingId" type="button" @click="resetForm">Cancel</button>
        </div>
      </form>
    </div>

    <div class="card">
      <h2>Locations</h2>
      <p v-if="locations.length === 0" class="muted">No locations yet.</p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Parent</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="l in locations" :key="l.id">
              <td>{{ l.name }}</td>
              <td class="muted">{{ parentName(l) }}</td>
              <td class="row-actions">
                <button @click="handleEdit(l)">Edit</button>
                <button class="danger" @click="handleDelete(l.id)">Delete</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
