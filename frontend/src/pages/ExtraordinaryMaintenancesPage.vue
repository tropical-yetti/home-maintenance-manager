<script setup>
import { computed, onMounted, reactive, ref, watch } from "vue";
import { api } from "../api/client.js";

const emptyForm = {
  appliance_id: "",
  performed_at: "",
  description: "",
  replaced_maintenance_item_id: "",
  notes: "",
};

const entries = ref([]);
const appliances = ref([]);
const maintenanceItems = ref([]);
const form = reactive({ ...emptyForm });
const editingId = ref(null);
const error = ref(null);

function load() {
  api
    .get("/extraordinary-maintenances")
    .then((data) => {
      entries.value = data;
    })
    .catch((e) => {
      error.value = e.message;
    });
  api
    .get("/appliances")
    .then((data) => {
      appliances.value = data;
    })
    .catch((e) => {
      error.value = e.message;
    });
  api
    .get("/maintenance-items")
    .then((data) => {
      maintenanceItems.value = data;
    })
    .catch((e) => {
      error.value = e.message;
    });
}

onMounted(load);

const itemsForAppliance = computed(() =>
  maintenanceItems.value.filter(
    (item) => String(item.appliance_id) === String(form.appliance_id)
  )
);

// Changing the appliance invalidates whatever replaced-item was picked for the
// previous appliance, matching the React version's combined onChange behavior.
// flush: "sync" matters here: handleEdit() below sets appliance_id and then
// replaced_maintenance_item_id in the same synchronous block. With the default
// deferred flush, this watcher would run after handleEdit finishes and wipe out
// the replaced_maintenance_item_id it had just set.
watch(
  () => form.appliance_id,
  () => {
    form.replaced_maintenance_item_id = "";
  },
  { flush: "sync" }
);

function resetForm() {
  Object.assign(form, emptyForm);
  editingId.value = null;
}

async function handleSubmit() {
  error.value = null;
  const payload = {
    appliance_id: Number(form.appliance_id),
    performed_at: form.performed_at,
    description: form.description,
    replaced_maintenance_item_id: form.replaced_maintenance_item_id
      ? Number(form.replaced_maintenance_item_id)
      : null,
    notes: form.notes || null,
  };
  try {
    if (editingId.value) {
      await api.put(`/extraordinary-maintenances/${editingId.value}`, payload);
    } else {
      await api.post("/extraordinary-maintenances", payload);
    }
    resetForm();
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function handleEdit(entry) {
  editingId.value = entry.id;
  form.appliance_id = String(entry.appliance_id);
  form.performed_at = entry.performed_at;
  form.description = entry.description;
  form.replaced_maintenance_item_id = entry.replaced_maintenance_item_id
    ? String(entry.replaced_maintenance_item_id)
    : "";
  form.notes = entry.notes || "";
}

async function handleDelete(id) {
  if (!confirm("Delete this extraordinary maintenance record?")) return;
  error.value = null;
  try {
    await api.del(`/extraordinary-maintenances/${id}`);
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function applianceName(id) {
  return appliances.value.find((a) => a.id === id)?.name || "—";
}

function maintenanceItemName(id) {
  if (!id) return "—";
  return maintenanceItems.value.find((m) => m.id === id)?.name || "—";
}
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <div class="card">
      <h2>{{ editingId ? "Edit extraordinary maintenance" : "New extraordinary maintenance" }}</h2>
      <form @submit.prevent="handleSubmit">
        <div class="form-grid">
          <div class="field">
            <label>Appliance *</label>
            <select v-model="form.appliance_id" required>
              <option value="" disabled>Select an appliance</option>
              <option v-for="a in appliances" :key="a.id" :value="a.id">{{ a.name }}</option>
            </select>
          </div>
          <div class="field">
            <label>Date *</label>
            <input type="date" v-model="form.performed_at" required />
          </div>
          <div class="field">
            <label>Replaced maintenance item (optional)</label>
            <select v-model="form.replaced_maintenance_item_id" :disabled="!form.appliance_id">
              <option value="">None</option>
              <option v-for="item in itemsForAppliance" :key="item.id" :value="item.id">
                {{ item.name }}
              </option>
            </select>
          </div>
        </div>
        <div class="field" style="margin-bottom: 0.75rem">
          <label>Description *</label>
          <textarea
            v-model="form.description"
            placeholder="What happened and what was done"
            required
          />
        </div>
        <div class="field" style="margin-bottom: 0.75rem">
          <label>Notes (optional)</label>
          <textarea v-model="form.notes" />
        </div>
        <div class="form-actions">
          <button type="submit" class="primary">
            {{ editingId ? "Save changes" : "Add record" }}
          </button>
          <button v-if="editingId" type="button" @click="resetForm">Cancel</button>
        </div>
      </form>
    </div>

    <div class="card">
      <h2>Extraordinary maintenances</h2>
      <p v-if="entries.length === 0" class="muted">No extraordinary maintenance records yet.</p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Appliance</th>
              <th>Description</th>
              <th>Replaced item</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="entry in entries" :key="entry.id">
              <td>{{ entry.performed_at }}</td>
              <td>{{ applianceName(entry.appliance_id) }}</td>
              <td>{{ entry.description }}</td>
              <td class="muted">{{ maintenanceItemName(entry.replaced_maintenance_item_id) }}</td>
              <td class="row-actions">
                <button @click="handleEdit(entry)">Edit</button>
                <button class="danger" @click="handleDelete(entry.id)">Delete</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
