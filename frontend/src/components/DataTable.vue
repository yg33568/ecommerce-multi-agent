<template>
  <div class="data-table-wrap">
    <table v-if="columns && rows">
      <thead>
        <tr>
          <th v-for="col in columns" :key="col">{{ col }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(row, ri) in rows" :key="ri">
          <td v-for="(val, ci) in row" :key="ci">{{ formatVal(val) }}</td>
        </tr>
      </tbody>
    </table>
    <p v-if="totalRows > rows.length" class="more">Showing {{ rows.length }} of {{ totalRows }} rows</p>
  </div>
</template>

<script setup>
defineProps({
  columns: { type: Array, default: () => [] },
  rows: { type: Array, default: () => [] },
  totalRows: { type: Number, default: 0 },
})

function formatVal(v) {
  if (v === null || v === undefined) return '-'
  if (typeof v === 'number') {
    if (Number.isInteger(v) && v > 1000) return v.toLocaleString()
    return v % 1 === 0 ? v : parseFloat(v.toFixed(2))
  }
  return String(v)
}
</script>

<style scoped>
.data-table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th { background: #f8fafc; padding: 8px 12px; text-align: left; border-bottom: 2px solid #4a9eff; color: #4b5563; font-weight: 600; white-space: nowrap; }
td { padding: 6px 12px; border-bottom: 1px solid #f1f3f5; white-space: nowrap; color: #374151; }
tr:hover td { background: #f0f5ff; }
.more { text-align: center; color: #9ca3af; font-size: 12px; padding: 8px; }
</style>
