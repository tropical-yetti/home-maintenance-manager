<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { api } from "../api/client.js";

const emptyForm = {
  name: "",
  specialty: "",
  phone: "",
  email: "",
  notes: "",
};

const providers = ref([]);
const workOrders = ref([]);
const form = reactive({ ...emptyForm });
const editingId = ref(null);
const error = ref(null);
// Controls the slide-over drawer (PLAN.md §6, Fase 5) — same convention as the
// other redesigned pages.
const showForm = ref(false);

function load() {
  api
    .get("/service-providers")
    .then((data) => {
      providers.value = data;
    })
    .catch((e) => {
      error.value = e.message;
    });
  api.get("/work-orders").then((data) => (workOrders.value = data));
}

onMounted(load);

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
    closeForm();
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function handleEdit(provider) {
  showForm.value = true;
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

// The DS mockup's "N jobs"/"On call" badge isn't a stored field — it's the real
// count of work orders logged against this provider.
function jobCount(provider) {
  return workOrders.value.filter((w) => w.provider_id === provider.id).length;
}

function jobsLabel(provider) {
  const count = jobCount(provider);
  if (count === 0) return "On call";
  return count === 1 ? "1 job" : `${count} jobs`;
}
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <section class="page-header">
      <div>
        <h1>Service Providers</h1>
        <p class="muted">Trusted technicians, plumbers, and electricians ready when a job needs a pro.</p>
      </div>
      <button type="button" class="primary" @click="openNewForm">
        <span class="material-symbols-outlined" aria-hidden="true">add</span>
        Add service provider
      </button>
    </section>

    <div class="card">
      <h2>Service providers</h2>
      <p v-if="providers.length === 0" class="muted">No service providers yet.</p>
      <div v-else class="plan-grid">
        <article v-for="p in providers" :key="p.id" class="plan-card">
          <header class="plan-card-header">
            <div>
              <h3>{{ p.name }}</h3>
              <p v-if="p.specialty" class="muted">{{ p.specialty }}</p>
            </div>
            <span class="badge-neutral">{{ jobsLabel(p) }}</span>
          </header>

          <div class="plan-card-body">
            <p v-if="p.notes" class="muted">{{ p.notes }}</p>
          </div>

          <footer class="plan-card-footer">
            <div class="sp-contact">
              <span v-if="p.phone">{{ p.phone }}</span>
              <span v-if="p.email">{{ p.email }}</span>
              <span v-if="!p.phone && !p.email" class="muted">No contact info</span>
            </div>
            <div class="card-actions">
              <button type="button" class="pill" @click="handleEdit(p)">Edit</button>
              <button
                type="button"
                class="icon-button danger"
                :aria-label="`Delete ${p.name}`"
                :title="`Delete ${p.name}`"
                @click="handleDelete(p.id)"
              >
                <span class="material-symbols-outlined" aria-hidden="true">delete</span>
              </button>
            </div>
          </footer>
        </article>
      </div>
    </div>

    <div v-if="showForm" class="form-drawer-overlay" @click="closeForm">
      <div class="form-drawer open" @click.stop>
        <div class="form-drawer-header">
          <h2>{{ editingId ? "Edit service provider" : "New service provider" }}</h2>
          <button type="button" class="form-drawer-close" aria-label="Close" @click="closeForm">
            <span class="material-symbols-outlined" aria-hidden="true">close</span>
          </button>
        </div>
        <div class="form-drawer-body">
          <form @submit.prevent="handleSubmit">
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Name *</label>
              <input v-model="form.name" required />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Specialty (optional)</label>
              <input v-model="form.specialty" placeholder="e.g. Refrigeration, Electrical" />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Phone (optional)</label>
              <input v-model="form.phone" />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Email (optional)</label>
              <input v-model="form.email" type="email" />
            </div>
            <div class="field" style="margin-bottom: 0.75rem">
              <label>Notes (optional)</label>
              <textarea v-model="form.notes" placeholder="Hours, warranty coverage, or preferred contact..." />
            </div>
            <div class="form-actions">
              <button type="submit" class="primary">
                {{ editingId ? "Save changes" : "Add service provider" }}
              </button>
              <button type="button" @click="closeForm">Cancel</button>
            </div>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>
