<script setup>
import { computed, onMounted, reactive, ref, watch } from "vue";
import { api } from "../api/client.js";

const WORK_TYPES = ["preventive", "corrective", "upgrade"];

const emptyForm = {
  asset_id: "",
  maintenance_plan_id: "",
  provider_id: "",
  work_type: "corrective",
  performed_at: "",
  meter_at_execution: "",
  description: "",
  cost: "",
  extends_life_months: "",
  notes: "",
};

const workOrders = ref([]);
const assets = ref([]);
const maintenancePlans = ref([]);
const providers = ref([]);
const supplies = ref([]);
const form = reactive({ ...emptyForm });
const supplyUsages = reactive([]);
const editingId = ref(null);
const error = ref(null);
// Controls the bottom-sheet/modal overlay (PLAN.md §5.1) — the form is only ever
// rendered while this is true; CSS alone decides whether it's positioned as a
// bottom sheet (mobile) or a centered modal (tablet/desktop), same breakpoint as
// the nav shell.
const showForm = ref(false);
const receiptFile = ref(null);
// Bumped on reset/edit so the file <input> remounts and visually clears — browsers
// don't let JS set a file input's displayed value, only recreating the element does.
const fileInputResetKey = ref(0);

function load() {
  api
    .get("/work-orders")
    .then((data) => {
      workOrders.value = data;
    })
    .catch((e) => {
      error.value = e.message;
    });
  api.get("/assets").then((data) => (assets.value = data));
  api.get("/maintenance-plans").then((data) => (maintenancePlans.value = data));
  api.get("/service-providers").then((data) => (providers.value = data));
  api.get("/supplies").then((data) => (supplies.value = data));
}

onMounted(load);

const plansForAsset = computed(() =>
  maintenancePlans.value.filter((plan) => String(plan.asset_id) === String(form.asset_id))
);

const editingWorkOrder = computed(() =>
  editingId.value ? workOrders.value.find((w) => w.id === editingId.value) : null
);

// flush: "sync" matters here, same as the old ExtraordinaryMaintenancesPage: handleEdit()
// below sets asset_id and then maintenance_plan_id in the same synchronous block, and the
// default deferred flush would run this watcher afterward and wipe the value back out.
watch(
  () => form.asset_id,
  () => {
    form.maintenance_plan_id = "";
  },
  { flush: "sync" }
);

function resetForm() {
  Object.assign(form, emptyForm);
  supplyUsages.splice(0, supplyUsages.length);
  editingId.value = null;
  receiptFile.value = null;
  fileInputResetKey.value++;
}

function openNewForm() {
  resetForm();
  showForm.value = true;
}

function closeForm() {
  resetForm();
  showForm.value = false;
}

async function uploadSelectedReceipt(workOrderId) {
  if (receiptFile.value) {
    await api.upload(`/work-orders/${workOrderId}/receipt`, receiptFile.value);
  }
}

function onReceiptFileChange(event) {
  receiptFile.value = event.target.files[0] || null;
}

async function handleRemoveReceipt() {
  if (!editingId.value) return;
  error.value = null;
  try {
    await api.del(`/work-orders/${editingId.value}/receipt`);
    load();
  } catch (err) {
    error.value = err.message;
  }
}

// disposition "inline" opens the file in the browser's own viewer (new tab);
// "attachment" forces a save-as download instead.
function receiptUrl(workOrderId, disposition = "inline") {
  return api.url(`/work-orders/${workOrderId}/receipt?disposition=${disposition}`);
}

function addSupplyUsageRow() {
  supplyUsages.push({ supply_id: "", quantity_used: "1" });
}

function removeSupplyUsageRow(index) {
  supplyUsages.splice(index, 1);
}

function decrementUsageQuantity(index) {
  const current = Number(supplyUsages[index].quantity_used) || 1;
  supplyUsages[index].quantity_used = String(Math.max(1, current - 1));
}

function incrementUsageQuantity(index) {
  const current = Number(supplyUsages[index].quantity_used) || 1;
  supplyUsages[index].quantity_used = String(current + 1);
}

async function handleSubmit() {
  error.value = null;
  const payload = {
    asset_id: Number(form.asset_id),
    maintenance_plan_id: form.maintenance_plan_id ? Number(form.maintenance_plan_id) : null,
    provider_id: form.provider_id ? Number(form.provider_id) : null,
    work_type: form.work_type,
    performed_at: form.performed_at,
    meter_at_execution: form.meter_at_execution === "" ? null : Number(form.meter_at_execution),
    description: form.description,
    cost: form.cost === "" ? "0.00" : form.cost,
    extends_life_months: form.extends_life_months === "" ? null : Number(form.extends_life_months),
    notes: form.notes || null,
    supply_usages: supplyUsages
      .filter((usage) => usage.supply_id !== "")
      .map((usage) => ({
        supply_id: Number(usage.supply_id),
        quantity_used: Number(usage.quantity_used),
      })),
  };
  try {
    let workOrderId = editingId.value;
    if (editingId.value) {
      await api.put(`/work-orders/${editingId.value}`, payload);
    } else {
      const created = await api.post("/work-orders", payload);
      workOrderId = created.id;
    }
    await uploadSelectedReceipt(workOrderId);
    closeForm();
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function handleEdit(workOrder) {
  showForm.value = true;
  editingId.value = workOrder.id;
  form.asset_id = String(workOrder.asset_id);
  form.maintenance_plan_id = workOrder.maintenance_plan_id
    ? String(workOrder.maintenance_plan_id)
    : "";
  form.provider_id = workOrder.provider_id ? String(workOrder.provider_id) : "";
  form.work_type = workOrder.work_type;
  form.performed_at = workOrder.performed_at;
  form.meter_at_execution = workOrder.meter_at_execution ?? "";
  form.description = workOrder.description;
  form.cost = workOrder.cost ?? "";
  form.extends_life_months = workOrder.extends_life_months ?? "";
  form.notes = workOrder.notes || "";
  supplyUsages.splice(0, supplyUsages.length);
  for (const usage of workOrder.supply_usages) {
    supplyUsages.push({
      supply_id: String(usage.supply_id),
      quantity_used: String(usage.quantity_used),
    });
  }
  receiptFile.value = null;
  fileInputResetKey.value++;
}

async function handleDelete(id) {
  if (!confirm("Delete this work order?")) return;
  error.value = null;
  try {
    await api.del(`/work-orders/${id}`);
    load();
  } catch (err) {
    error.value = err.message;
  }
}

function assetName(id) {
  return assets.value.find((a) => a.id === id)?.name || "—";
}

function planName(id) {
  if (!id) return "—";
  return maintenancePlans.value.find((p) => p.id === id)?.name || "—";
}

function providerName(id) {
  if (!id) return "—";
  return providers.value.find((p) => p.id === id)?.name || "—";
}
</script>

<template>
  <div>
    <div v-if="error" class="error-banner">{{ error }}</div>

    <div class="card">
      <div class="list-header">
        <h2>Work orders</h2>
        <button type="button" class="primary" @click="openNewForm">+ New work order</button>
      </div>
      <p v-if="workOrders.length === 0" class="muted">No work orders yet.</p>
      <div v-else class="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Asset</th>
              <th>Type</th>
              <th>Plan</th>
              <th>Provider</th>
              <th>Description</th>
              <th>Cost</th>
              <th>Meter</th>
              <th>Receipt</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="wo in workOrders" :key="wo.id">
              <td>{{ wo.performed_at }}</td>
              <td>{{ assetName(wo.asset_id) }}</td>
              <td class="muted">{{ wo.work_type }}</td>
              <td class="muted">{{ planName(wo.maintenance_plan_id) }}</td>
              <td class="muted">{{ providerName(wo.provider_id) }}</td>
              <td>{{ wo.description }}</td>
              <td class="muted">{{ Number(wo.cost).toFixed(2) }}</td>
              <td class="muted">{{ wo.meter_at_execution ?? "—" }}</td>
              <td>
                <a v-if="wo.receipt_original_name" :href="receiptUrl(wo.id)" target="_blank">
                  {{ wo.receipt_original_name }}
                </a>
                <span v-else class="muted">—</span>
              </td>
              <td class="row-actions">
                <button @click="handleEdit(wo)">Edit</button>
                <button class="danger" @click="handleDelete(wo.id)">Delete</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-if="showForm" class="wo-sheet-overlay" @click="closeForm">
      <div class="wo-sheet card" @click.stop>
        <div class="wo-sheet-header">
          <h2>{{ editingId ? "Edit work order" : "New work order" }}</h2>
          <button type="button" class="wo-sheet-close" aria-label="Close" @click="closeForm">
            ✕
          </button>
        </div>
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
            <label>Maintenance plan (optional)</label>
            <select v-model="form.maintenance_plan_id" :disabled="!form.asset_id">
              <option value="">None</option>
              <option v-for="plan in plansForAsset" :key="plan.id" :value="plan.id">
                {{ plan.name }}
              </option>
            </select>
          </div>
          <div class="field">
            <label>Type *</label>
            <select v-model="form.work_type" required>
              <option v-for="t in WORK_TYPES" :key="t" :value="t">{{ t }}</option>
            </select>
          </div>
          <div class="field">
            <label>Service provider (optional)</label>
            <select v-model="form.provider_id">
              <option value="">None</option>
              <option v-for="p in providers" :key="p.id" :value="p.id">{{ p.name }}</option>
            </select>
          </div>
          <div class="field">
            <label>Date *</label>
            <input type="date" v-model="form.performed_at" required />
          </div>
          <div class="field">
            <label>Cost (optional)</label>
            <input type="number" step="0.01" min="0" v-model="form.cost" placeholder="0.00" />
          </div>
          <div class="field">
            <label>Meter reading at execution (optional)</label>
            <input type="number" step="1" min="0" v-model="form.meter_at_execution" />
          </div>
          <div v-if="form.work_type === 'upgrade'" class="field">
            <label>Extends useful life, in months (optional)</label>
            <input type="number" step="1" min="0" v-model="form.extends_life_months" />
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

        <div class="field" style="margin-bottom: 0.75rem">
          <label>Receipt (optional, PDF or photo)</label>
          <div v-if="editingWorkOrder?.receipt_original_name" class="row-actions">
            <a :href="receiptUrl(editingId)" target="_blank">
              {{ editingWorkOrder.receipt_original_name }}
            </a>
            <a :href="receiptUrl(editingId, 'attachment')">Download</a>
            <button type="button" class="danger" @click="handleRemoveReceipt">Remove</button>
          </div>
          <input
            :key="`receipt-${fileInputResetKey}`"
            type="file"
            accept="application/pdf,image/jpeg,image/png"
            capture="environment"
            @change="onReceiptFileChange"
          />
        </div>

        <div class="field" style="margin-bottom: 0.75rem">
          <label>Supplies used (optional)</label>
          <div v-for="(usage, index) in supplyUsages" :key="index" class="form-grid">
            <div class="field">
              <select v-model="usage.supply_id">
                <option value="" disabled>Select a supply</option>
                <option v-for="s in supplies" :key="s.id" :value="s.id">{{ s.name }}</option>
              </select>
            </div>
            <div class="field">
              <div class="stepper">
                <button type="button" @click="decrementUsageQuantity(index)">-</button>
                <input type="number" min="1" v-model="usage.quantity_used" />
                <button type="button" @click="incrementUsageQuantity(index)">+</button>
              </div>
            </div>
            <div class="field">
              <button type="button" @click="removeSupplyUsageRow(index)">Remove</button>
            </div>
          </div>
          <button type="button" @click="addSupplyUsageRow">Add supply</button>
        </div>

        <div class="form-actions">
          <button type="submit" class="primary">
            {{ editingId ? "Save changes" : "Add work order" }}
          </button>
          <button type="button" @click="closeForm">Cancel</button>
        </div>
      </form>
      </div>
    </div>
  </div>
</template>
