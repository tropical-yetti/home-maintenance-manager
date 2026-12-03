<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import { api } from "../api/client.js";

const emptyForm = {
  name: "",
  brand: "",
  model: "",
  description: "",
  purchase_value: "",
  purchase_date: "",
  useful_life_years: "",
  warranty_expiry_date: "",
  replacement_value: "",
  residual_value: "0",
};

const appliances = ref([]);
const form = reactive({ ...emptyForm });
const editingId = ref(null);
const error = ref(null);
const instructionManualFile = ref(null);
const serviceManualFile = ref(null);
// Bumped on reset/edit so the file <input> elements remount and visually clear —
// browsers don't let JS set a file input's displayed value, only recreating the
// element does that.
const fileInputResetKey = ref(0);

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

const editingAppliance = computed(() =>
  editingId.value ? appliances.value.find((a) => a.id === editingId.value) : null
);

function resetForm() {
  Object.assign(form, emptyForm);
  editingId.value = null;
  instructionManualFile.value = null;
  serviceManualFile.value = null;
  fileInputResetKey.value++;
}

async function uploadSelectedManuals(applianceId) {
  if (instructionManualFile.value) {
    await api.upload(`/appliances/${applianceId}/manuals/instruction`, instructionManualFile.value);
  }
  if (serviceManualFile.value) {
    await api.upload(`/appliances/${applianceId}/manuals/service`, serviceManualFile.value);
  }
}

async function handleSubmit() {
  error.value = null;
  const payload = {
    name: form.name,
    brand: form.brand || null,
    model: form.model || null,
    description: form.description || null,
    purchase_value: form.purchase_value === "" ? null : form.purchase_value,
    purchase_date: form.purchase_date || null,
    useful_life_years: form.useful_life_years === "" ? null : Number(form.useful_life_years),
    warranty_expiry_date: form.warranty_expiry_date || null,
    replacement_value: form.replacement_value === "" ? null : form.replacement_value,
    residual_value: form.residual_value === "" ? 0 : Number(form.residual_value),
  };
  try {
    let applianceId = editingId.value;
    if (editingId.value) {
      await api.put(`/appliances/${editingId.value}`, payload);
    } else {
      const created = await api.post("/appliances", payload);
      applianceId = created.id;
    }
    await uploadSelectedManuals(applianceId);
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
  form.purchase_value = appliance.purchase_value ?? "";
  form.purchase_date = appliance.purchase_date || "";
  form.useful_life_years = appliance.useful_life_years ?? "";
  form.warranty_expiry_date = appliance.warranty_expiry_date || "";
  form.replacement_value = appliance.replacement_value ?? "";
  form.residual_value = appliance.residual_value ?? "0";
  instructionManualFile.value = null;
  serviceManualFile.value = null;
  fileInputResetKey.value++;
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

async function handleRemoveManual(manualType) {
  if (!editingId.value) return;
  error.value = null;
  try {
    await api.del(`/appliances/${editingId.value}/manuals/${manualType}`);
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function onInstructionFileChange(event) {
  instructionManualFile.value = event.target.files[0] || null;
}

function onServiceFileChange(event) {
  serviceManualFile.value = event.target.files[0] || null;
}

function brandModel(a) {
  return [a.brand, a.model].filter(Boolean).join(" / ") || "—";
}

function purchaseInfo(a) {
  const parts = [];
  if (a.purchase_value != null) parts.push(Number(a.purchase_value).toFixed(2));
  if (a.purchase_date) parts.push(a.purchase_date);
  if (a.useful_life_years != null) parts.push(`${a.useful_life_years}y`);
  return parts.join(" • ") || "—";
}

// Residual value is omitted when it's the common default (0) to avoid cluttering every
// row with "Residual 0.00" — it only shows up once someone actually sets it.
function capexInfo(a) {
  const parts = [];
  if (a.warranty_expiry_date) parts.push(`Warranty until ${a.warranty_expiry_date}`);
  if (a.replacement_value != null) parts.push(`Replacement ${Number(a.replacement_value).toFixed(2)}`);
  if (a.residual_value != null && Number(a.residual_value) !== 0) {
    parts.push(`Residual ${Number(a.residual_value).toFixed(2)}`);
  }
  return parts.join(" • ") || "—";
}

// disposition "inline" opens the PDF in the browser's own viewer (new tab);
// "attachment" forces a save-as download instead.
function manualUrl(applianceId, manualType, disposition = "inline") {
  return api.url(`/appliances/${applianceId}/manuals/${manualType}?disposition=${disposition}`);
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
        <div class="form-grid" style="margin-bottom: 0.75rem">
          <div class="field">
            <label>Purchase value (optional)</label>
            <input v-model="form.purchase_value" type="number" step="0.01" min="0" />
          </div>
          <div class="field">
            <label>Purchase date (optional)</label>
            <input v-model="form.purchase_date" type="date" />
          </div>
          <div class="field">
            <label>Useful life, in years (optional)</label>
            <input v-model="form.useful_life_years" type="number" step="1" min="0" />
          </div>
        </div>
        <div class="form-grid" style="margin-bottom: 0.75rem">
          <div class="field">
            <label>Warranty expiry (optional)</label>
            <input v-model="form.warranty_expiry_date" type="date" />
          </div>
          <div class="field">
            <label>Replacement value (optional)</label>
            <input v-model="form.replacement_value" type="number" step="0.01" min="0" />
          </div>
          <div class="field">
            <label>Residual value</label>
            <input v-model="form.residual_value" type="number" step="0.01" min="0" />
          </div>
        </div>
        <div class="form-grid" style="margin-bottom: 0.75rem">
          <div class="field">
            <label>Instruction manual (optional, PDF)</label>
            <div v-if="editingAppliance?.instruction_manual_original_name" class="row-actions">
              <a :href="manualUrl(editingId, 'instruction')" target="_blank">
                {{ editingAppliance.instruction_manual_original_name }}
              </a>
              <a :href="manualUrl(editingId, 'instruction', 'attachment')">Download</a>
              <button type="button" class="danger" @click="handleRemoveManual('instruction')">
                Remove
              </button>
            </div>
            <input
              :key="`instruction-${fileInputResetKey}`"
              type="file"
              accept="application/pdf"
              @change="onInstructionFileChange"
            />
          </div>
          <div class="field">
            <label>Service manual (optional, PDF)</label>
            <div v-if="editingAppliance?.service_manual_original_name" class="row-actions">
              <a :href="manualUrl(editingId, 'service')" target="_blank">
                {{ editingAppliance.service_manual_original_name }}
              </a>
              <a :href="manualUrl(editingId, 'service', 'attachment')">Download</a>
              <button type="button" class="danger" @click="handleRemoveManual('service')">
                Remove
              </button>
            </div>
            <input
              :key="`service-${fileInputResetKey}`"
              type="file"
              accept="application/pdf"
              @change="onServiceFileChange"
            />
          </div>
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
              <th>Purchase</th>
              <th>Warranty / Replacement</th>
              <th>Manuals</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="a in appliances" :key="a.id">
              <td>{{ a.name }}</td>
              <td class="muted">{{ brandModel(a) }}</td>
              <td class="muted">{{ a.description || "—" }}</td>
              <td class="muted">{{ purchaseInfo(a) }}</td>
              <td class="muted">{{ capexInfo(a) }}</td>
              <td>
                <div class="row-actions">
                  <template v-if="a.instruction_manual_original_name">
                    <a :href="manualUrl(a.id, 'instruction')" target="_blank">Instructions</a>
                    <a :href="manualUrl(a.id, 'instruction', 'attachment')" title="Download instruction manual">⬇</a>
                  </template>
                  <template v-if="a.service_manual_original_name">
                    <a :href="manualUrl(a.id, 'service')" target="_blank">Service</a>
                    <a :href="manualUrl(a.id, 'service', 'attachment')" title="Download service manual">⬇</a>
                  </template>
                  <span
                    v-if="!a.instruction_manual_original_name && !a.service_manual_original_name"
                    class="muted"
                    >—</span
                  >
                </div>
              </td>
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
