<template>
  <div class="kpi-card" :class="[`tone-${tone}`, { highlight }]">
    <div class="kpi-top">
      <span class="kpi-label">{{ label }}</span>
      <span v-if="tag" class="badge" :class="tagClass">{{ tag }}</span>
    </div>
    <div class="kpi-value num">{{ value }}</div>
    <div v-if="sub" class="kpi-sub num">{{ sub }}</div>
  </div>
</template>

<script setup>
defineProps({
  label: { type: String, required: true },
  value: { type: String, required: true },
  sub: { type: String, default: "" },
  tag: { type: String, default: "" },
  tagClass: { type: String, default: "badge-muted" },
  tone: { type: String, default: "neutral" }, // neutral | navy | emerald | amber | crimson
  highlight: { type: Boolean, default: false },
});
</script>

<style scoped>
.kpi-card {
  background: var(--bg-surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  position: relative;
  overflow: hidden;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

.kpi-card::before {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 3px;
  background: transparent;
}

.kpi-card.tone-navy::before {
  background: var(--navy);
}
.kpi-card.tone-emerald::before {
  background: var(--emerald);
}
.kpi-card.tone-amber::before {
  background: var(--amber);
}
.kpi-card.tone-crimson::before {
  background: var(--crimson);
}

.kpi-card.highlight {
  border-color: #93c5fd;
  background: linear-gradient(180deg, #ffffff 0%, #f8fbff 100%);
}

.kpi-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.kpi-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-muted);
}

.kpi-value {
  font-size: 24px;
  font-weight: 700;
  color: var(--ink-primary);
  line-height: 1.2;
  letter-spacing: -0.02em;
}

.kpi-sub {
  font-size: 12px;
  color: var(--ink-muted);
  line-height: 1.35;
}
</style>
