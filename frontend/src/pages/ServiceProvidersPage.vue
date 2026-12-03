<script setup>
import { onMounted, reactive, ref } from "vue";
import { api } from "../api/client.js";

const emptyForm = {
  name: "",
  specialty: "",
  phone: "",
  email: "",
  notes: "",
};

const providers = ref([]);
const form = reactive({ ...emptyForm });
const editingId = ref(null);
const error = ref(null);

function load() {
  api
    .get("/service-providers")
    .then((data) => {
      providers.value = data;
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
    specialty: form.specialty || null,
    phone: form.phone || null,
    email: form.email || null,
    notes: form.notes || null,
  };
  try {
    if (editingId.value) {
      await api.put(`/service-providers/${editingId.value}`, payload);
    } else {
      await api.post("/service-providers", payload);
    }
    resetForm();
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function handleEdit(provider) {
  editingId.value = provider.id;
  form.name = provider.name;
  form.specialty = provider.specialty || "";
  form.phone = provider.phone || "";
  form.email = provider.email || "";
  form.notes = provider.notes || "";
}

async function handleDelete(id) {
  if (!confirm("Delete this service provider?")) return;
  error.value = null;
  try {
    await api.del(`/service-providers/${id}`);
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
      <h2>{{ editingId ? "Edit service provider" : "New service provider" }}</h2>
      <form @submit.prevent="handleSubmit">
        <div class="form-grid">
          <div class="field">
            <label>Name *</label>
            <input v-model="form.name" required />
          </div>
          <div class="field">
            <label>Specialty (optional)</label>
            <input v-model="form.specialty" placeholder="e.g. Refrigeration, Electrical" />
          </div>
          <div class="field">
            <label>Phone (optional)</label>
            <input v-model="form.phone" />
          </div>
          <div class="field">
            <label>Email (optional)</label>
            <input v-model="form.email" type="email" />
          </div>
        </div>
        <div class="field" style="margin-bottom: 0.75rem">
          <label>Notes (optional)</label>
          <textarea v-model="form.notes" />
        </div>
        <div class="form-actions">
          <button type="submit" class="primary">
            {{ editingId ? "Save changes" : "Add service provider" }}
          </button>
          <button v-if="editingId" type="button" @click="resetForm">Cancel</button>
        </div>
      </form>
    </div>

    <div class="card">
      <h2>Service providers</h2>
      <p v-if="providers.length === 0" class="muted">No service providers yet.</p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Specialty</th>
              <th>Phone</th>
              <th>Email</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in providers" :key="p.id">
              <td>{{ p.name }}</td>
              <td class="muted">{{ p.specialty || "—" }}</td>
              <td class="muted">{{ p.phone || "—" }}</td>
              <td class="muted">{{ p.email || "—" }}</td>
              <td class="row-actions">
                <button @click="handleEdit(p)">Edit</button>
                <button class="danger" @click="handleDelete(p.id)">Delete</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
