<script setup>
import { onMounted, reactive, ref } from "vue";
import { api } from "../api/client.js";

const emptyForm = {
  appliance_id: "",
  sku: "",
  name: "",
  description: "",
  interval_months: "",
  quantity_in_stock: "",
  estimated_cost: "",
};

const items = ref([]);
const appliances = ref([]);
const form = reactive({ ...emptyForm });
const editingId = ref(null);
const error = ref(null);

function load() {
  api
    .get("/maintenance-items")
    .then((data) => {
      items.value = data;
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
}

onMounted(load);

function resetForm() {
  Object.assign(form, emptyForm);
  editingId.value = null;
}

async function handleSubmit() {
  error.value = null;
  const payload = {
    appliance_id: Number(form.appliance_id),
    sku: form.sku || null,
    name: form.name,
    description: form.description || null,
    interval_months: Number(form.interval_months),
    quantity_in_stock: form.quantity_in_stock === "" ? null : Number(form.quantity_in_stock),
    estimated_cost: form.estimated_cost === "" ? null : form.estimated_cost,
  };
  try {
    if (editingId.value) {
      await api.put(`/maintenance-items/${editingId.value}`, payload);
    } else {
      await api.post("/maintenance-items", payload);
    }
    resetForm();
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function handleEdit(item) {
  editingId.value = item.id;
  form.appliance_id = String(item.appliance_id);
  form.sku = item.sku || "";
  form.name = item.name;
  form.description = item.description || "";
  form.interval_months = String(item.interval_months);
  form.quantity_in_stock = item.quantity_in_stock ?? "";
  form.estimated_cost = item.estimated_cost ?? "";
}

async function handleDelete(id) {
  if (!confirm("Delete this maintenance item?")) return;
  error.value = null;
  try {
    await api.del(`/maintenance-items/${id}`);
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function applianceName(id) {
  return appliances.value.find((a) => a.id === id)?.name || "—";
}
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <div class="card">
      <h2>{{ editingId ? "Edit maintenance item" : "New maintenance item" }}</h2>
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
            <label>Name *</label>
            <input
              v-model="form.name"
              placeholder="e.g. Filter replacement, Washing"
              required
            />
          </div>
          <div class="field">
            <label>SKU (optional)</label>
            <input v-model="form.sku" />
          </div>
          <div class="field">
            <label>Interval (months) *</label>
            <input type="number" min="1" v-model="form.interval_months" required />
          </div>
          <div class="field">
            <label>Quantity in stock (optional)</label>
            <input
              type="number"
              min="0"
              v-model="form.quantity_in_stock"
              placeholder="Spare parts on hand"
            />
          </div>
          <div class="field">
            <label>Estimated cost (optional)</label>
            <input
              type="number"
              step="0.01"
              min="0"
              v-model="form.estimated_cost"
              placeholder="Labor + parts, per occurrence"
            />
          </div>
        </div>
        <div class="field" style="margin-bottom: 0.75rem">
          <label>Description (optional)</label>
          <textarea v-model="form.description" />
        </div>
        <div class="form-actions">
          <button type="submit" class="primary">
            {{ editingId ? "Save changes" : "Add maintenance item" }}
          </button>
          <button v-if="editingId" type="button" @click="resetForm">Cancel</button>
        </div>
      </form>
    </div>

    <div class="card">
      <h2>Maintenance items</h2>
      <p v-if="items.length === 0" class="muted">No maintenance items yet.</p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Appliance</th>
              <th>Name</th>
              <th>SKU</th>
              <th>Interval</th>
              <th>Stock</th>
              <th>Est. cost</th>
              <th>Last performed</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in items" :key="item.id">
              <td>{{ applianceName(item.appliance_id) }}</td>
              <td>{{ item.name }}</td>
              <td class="muted">{{ item.sku || "—" }}</td>
              <td>{{ item.interval_months }} mo</td>
              <td class="muted">{{ item.quantity_in_stock ?? "—" }}</td>
              <td class="muted">{{ item.estimated_cost != null ? Number(item.estimated_cost).toFixed(2) : "—" }}</td>
              <td class="muted">{{ item.last_performed_at || "never" }}</td>
              <td class="row-actions">
                <button @click="handleEdit(item)">Edit</button>
                <button class="danger" @click="handleDelete(item.id)">Delete</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
