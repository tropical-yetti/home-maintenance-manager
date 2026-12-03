<script setup>
import { onMounted, reactive, ref } from "vue";
import { api } from "../api/client.js";

const emptyForm = {
  asset_id: "",
  sku: "",
  name: "",
  description: "",
  interval_months: "",
  quantity_in_stock: "",
  estimated_cost: "",
};

const plans = ref([]);
const assets = ref([]);
const form = reactive({ ...emptyForm });
const editingId = ref(null);
const error = ref(null);

function load() {
  api
    .get("/maintenance-plans")
    .then((data) => {
      plans.value = data;
    })
    .catch((e) => {
      error.value = e.message;
    });
  api
    .get("/assets")
    .then((data) => {
      assets.value = data;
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
    asset_id: Number(form.asset_id),
    sku: form.sku || null,
    name: form.name,
    description: form.description || null,
    interval_months: Number(form.interval_months),
    quantity_in_stock: form.quantity_in_stock === "" ? null : Number(form.quantity_in_stock),
    estimated_cost: form.estimated_cost === "" ? null : form.estimated_cost,
  };
  try {
    if (editingId.value) {
      await api.put(`/maintenance-plans/${editingId.value}`, payload);
    } else {
      await api.post("/maintenance-plans", payload);
    }
    resetForm();
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function handleEdit(plan) {
  editingId.value = plan.id;
  form.asset_id = String(plan.asset_id);
  form.sku = plan.sku || "";
  form.name = plan.name;
  form.description = plan.description || "";
  form.interval_months = String(plan.interval_months);
  form.quantity_in_stock = plan.quantity_in_stock ?? "";
  form.estimated_cost = plan.estimated_cost ?? "";
}

async function handleDelete(id) {
  if (!confirm("Delete this maintenance plan?")) return;
  error.value = null;
  try {
    await api.del(`/maintenance-plans/${id}`);
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function assetName(id) {
  return assets.value.find((a) => a.id === id)?.name || "—";
}
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <div class="card">
      <h2>{{ editingId ? "Edit maintenance plan" : "New maintenance plan" }}</h2>
      <form @submit.prevent="handleSubmit">
        <div class="form-grid">
          <div class="field">
            <label>Asset *</label>
            <select v-model="form.asset_id" required>
              <option value="" disabled>Select an asset</option>
              <option v-for="a in assets" :key="a.id" :value="a.id">{{ a.name }}</option>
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
            {{ editingId ? "Save changes" : "Add maintenance plan" }}
          </button>
          <button v-if="editingId" type="button" @click="resetForm">Cancel</button>
        </div>
      </form>
    </div>

    <div class="card">
      <h2>Maintenance plans</h2>
      <p v-if="plans.length === 0" class="muted">No maintenance plans yet.</p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Asset</th>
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
            <tr v-for="plan in plans" :key="plan.id">
              <td>{{ assetName(plan.asset_id) }}</td>
              <td>{{ plan.name }}</td>
              <td class="muted">{{ plan.sku || "—" }}</td>
              <td>{{ plan.interval_months }} mo</td>
              <td class="muted">{{ plan.quantity_in_stock ?? "—" }}</td>
              <td class="muted">{{ plan.estimated_cost != null ? Number(plan.estimated_cost).toFixed(2) : "—" }}</td>
              <td class="muted">{{ plan.last_performed_at || "never" }}</td>
              <td class="row-actions">
                <button @click="handleEdit(plan)">Edit</button>
                <button class="danger" @click="handleDelete(plan.id)">Delete</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
