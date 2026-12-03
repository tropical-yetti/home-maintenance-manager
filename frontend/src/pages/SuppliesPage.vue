<script setup>
import { onMounted, reactive, ref } from "vue";
import { api } from "../api/client.js";

const emptyForm = {
  name: "",
  sku: "",
  description: "",
  unit: "",
  quantity_in_stock: "",
  unit_cost: "",
};

const supplies = ref([]);
const form = reactive({ ...emptyForm });
const editingId = ref(null);
const error = ref(null);

function load() {
  api
    .get("/supplies")
    .then((data) => {
      supplies.value = data;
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
    name: form.name,
    sku: form.sku || null,
    description: form.description || null,
    unit: form.unit || null,
    quantity_in_stock: form.quantity_in_stock === "" ? null : Number(form.quantity_in_stock),
    unit_cost: form.unit_cost === "" ? null : Number(form.unit_cost),
  };
  try {
    if (editingId.value) {
      await api.put(`/supplies/${editingId.value}`, payload);
    } else {
      await api.post("/supplies", payload);
    }
    resetForm();
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function handleEdit(supply) {
  editingId.value = supply.id;
  form.name = supply.name;
  form.sku = supply.sku || "";
  form.description = supply.description || "";
  form.unit = supply.unit || "";
  form.quantity_in_stock = supply.quantity_in_stock ?? "";
  form.unit_cost = supply.unit_cost ?? "";
}

async function handleDelete(id) {
  if (!confirm("Delete this supply?")) return;
  error.value = null;
  try {
    await api.del(`/supplies/${id}`);
    load();
  } catch (err) {
    error.value = err.message;
  }
}
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <div class="card">
      <h2>{{ editingId ? "Edit supply" : "New supply" }}</h2>
      <form @submit.prevent="handleSubmit">
        <div class="form-grid">
          <div class="field">
            <label>Name *</label>
            <input v-model="form.name" required />
          </div>
          <div class="field">
            <label>SKU (optional)</label>
            <input v-model="form.sku" />
          </div>
          <div class="field">
            <label>Unit (optional)</label>
            <input v-model="form.unit" placeholder="e.g. unit, liter, pack" />
          </div>
          <div class="field">
            <label>Quantity in stock (optional)</label>
            <input type="number" min="0" v-model="form.quantity_in_stock" />
          </div>
          <div class="field">
            <label>Unit cost (optional)</label>
            <input type="number" min="0" step="0.01" v-model="form.unit_cost" />
          </div>
        </div>
        <div class="field" style="margin-bottom: 0.75rem">
          <label>Description (optional)</label>
          <textarea v-model="form.description" />
        </div>
        <div class="form-actions">
          <button type="submit" class="primary">
            {{ editingId ? "Save changes" : "Add supply" }}
          </button>
          <button v-if="editingId" type="button" @click="resetForm">Cancel</button>
        </div>
      </form>
    </div>

    <div class="card">
      <h2>Supplies</h2>
      <p v-if="supplies.length === 0" class="muted">No supplies yet.</p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>SKU</th>
              <th>Stock</th>
              <th>Unit cost</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in supplies" :key="s.id">
              <td>{{ s.name }}</td>
              <td class="muted">{{ s.sku || "—" }}</td>
              <td class="muted">{{ s.quantity_in_stock ?? "—" }} {{ s.unit || "" }}</td>
              <td class="muted">{{ s.unit_cost ?? "—" }}</td>
              <td class="row-actions">
                <button @click="handleEdit(s)">Edit</button>
                <button class="danger" @click="handleDelete(s.id)">Delete</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
