<script setup>
defineProps({
  fieldKey: { type: String, required: true },
  label: { type: String, required: true },
  sortKey: { type: String, default: null },
  sortDirection: { type: String, default: "asc" },
});
defineEmits(["sort"]);
</script>

<template>
  <th>
    <button type="button" class="sort-header" @click="$emit('sort', fieldKey)">
      {{ label }}
      <span v-if="sortKey === fieldKey" class="sort-arrow">{{
        sortDirection === "asc" ? " ▲" : " ▼"
      }}</span>
    </button>
  </th>
</template>
