<script setup>
import { onMounted, reactive, ref } from "vue";
import { api } from "../api/client.js";

const emptyForm = { name: "", brand: "", model: "", description: "" };

const appliances = ref([]);
const form = reactive({ ...emptyForm });
const editingId = ref(null);
const error = ref(null);

function load() {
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
    name: form.name,
    brand: form.brand || null,
    model: form.model || null,
    description: form.description || null,
  };
  try {
    if (editingId.value) {
      await api.put(`/appliances/${editingId.value}`, payload);
    } else {
      await api.post("/appliances", payload);
    }
    resetForm();
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function handleEdit(appliance) {
  editingId.value = appliance.id;
  form.name = appliance.name;
  form.brand = appliance.brand || "";
  form.model = appliance.model || "";
  form.description = appliance.description || "";
}

async function handleDelete(id) {
  if (!confirm("Delete this appliance and all its maintenance items?")) return;
  error.value = null;
  try {
    await api.del(`/appliances/${id}`);
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function brandModel(a) {
  return [a.brand, a.model].filter(Boolean).join(" / ") || "—";
}
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <div class="card">
      <h2>{{ editingId ? "Edit appliance" : "New appliance" }}</h2>
      <form @submit.prevent="handleSubmit">
        <div class="form-grid">
          <div class="field">
            <label>Name *</label>
            <input v-model="form.name" required />
          </div>
          <div class="field">
            <label>Brand (optional)</label>
            <input v-model="form.brand" />
          </div>
          <div class="field">
            <label>Model (optional)</label>
            <input v-model="form.model" />
          </div>
        </div>
        <div class="field" style="margin-bottom: 0.75rem">
          <label>Description (optional)</label>
          <textarea
            v-model="form.description"
            placeholder="e.g. dimensions, compatible models, location"
          />
        </div>
        <div class="form-actions">
          <button type="submit" class="primary">
            {{ editingId ? "Save changes" : "Add appliance" }}
          </button>
          <button v-if="editingId" type="button" @click="resetForm">Cancel</button>
        </div>
      </form>
    </div>

    <div class="card">
      <h2>Appliances</h2>
      <p v-if="appliances.length === 0" class="muted">No appliances yet.</p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Brand / Model</th>
              <th>Description</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="a in appliances" :key="a.id">
              <td>{{ a.name }}</td>
              <td class="muted">{{ brandModel(a) }}</td>
              <td class="muted">{{ a.description || "—" }}</td>
              <td class="row-actions">
                <button @click="handleEdit(a)">Edit</button>
                <button class="danger" @click="handleDelete(a.id)">Delete</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
