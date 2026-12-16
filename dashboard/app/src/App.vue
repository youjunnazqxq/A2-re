<template>
  <div v-if="!payload" class="empty-state">
    <h2>未检测到内嵌发布数据</h2>
    <p>请在 A2-re 目录运行 <code>python -m reproduce --refresh</code> 生成带数据的离线面板 <code>private/dashboard.html</code>。</p>
  </div>

  <div v-else class="app-shell">
    <!-- Top Navigation Bar -->
    <header class="topbar">
      <div class="topbar-inner">
        <div class="brand">
          <div class="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 36 36" width="36" height="36" fill="none" xmlns="http://www.w3.org/2000/svg">
              <defs>
                <linearGradient id="a2BrandGrad" x1="0" y1="0" x2="36" y2="36" gradientUnits="userSpaceOnUse">
                  <stop offset="0%" stop-color="#0F2942" />
                  <stop offset="100%" stop-color="#1D4ED8" />
                </linearGradient>
              </defs>
              <rect width="36" height="36" rx="10" fill="url(#a2BrandGrad)" />
              <path
                d="M18 6.5L27 10.2V17.4C27 23.1 23.1 27.6 18 29.5C12.9 27.6 9 23.1 9 17.4V10.2L18 6.5Z"
                fill="rgba(255,255,255,0.12)"
                stroke="rgba(255,255,255,0.88)"
                stroke-width="1.6"
                stroke-linejoin="round"
              />
              <path
                d="M13.2 20.5L16.3 17.4L18.8 19.6L23 14.5"
                stroke="#34D399"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
              <circle cx="23" cy="14.5" r="1.6" fill="#34D399" />
            </svg>
          </div>
          <h1 class="brand-title">消费信贷违约预测与模拟审批看板</h1>
        </div>

        <nav class="nav-tabs" aria-label="三页看板导航">
          <button
            v-for="tab in tabs"
            :key="tab.key"
            type="button"
            class="nav-tab"
            :class="{ active: activePage === tab.key }"
            @click="activePage = tab.key"
          >
            <span class="nav-step">{{ tab.step }}</span>
            <span>{{ tab.label }}</span>
          </button>
        </nav>

        <div class="meta-pill num">
          当前观察：{{ fmtInt(filteredIndices.length) }} / {{ fmtInt(payload.columns.n) }} 笔
        </div>
      </div>
    </header>

    <!-- Global Active Filter Bar -->
    <div v-if="hasFilter" class="filter-bar">
      <div class="filter-bar-inner">
        <div class="filter-left">
          <span class="filter-label">已选下钻条件：</span>
          <span v-for="chip in filterChips" :key="chip.dim" class="filter-chip">
            <span>{{ chip.dimTitle }}：{{ chip.label }}</span>
            <button type="button" aria-label="移除筛选" @click="removeFilter(chip.dim)">×</button>
          </span>
          <button type="button" class="btn btn-ghost btn-sm" @click="clearAllFilters">
            清除全部筛选
          </button>
        </div>
        <div class="filter-scope num">
          {{ fmtInt(filteredIndices.length) }} / {{ fmtInt(payload.columns.n) }} 笔 · 锁定阈值不变
        </div>
      </div>
    </div>

    <!-- Main View Area -->
    <main class="main-content">
      <PolicyView
        v-if="activePage === 'policy'"
        :payload="payload"
        :indices="filteredIndices"
        :all-indices="allIndices"
        :has-filter="hasFilter"
      />
      <RiskView
        v-else-if="activePage === 'risk'"
        :payload="payload"
        :indices="filteredIndices"
        :active-filters="activeFilters"
        :has-filter="hasFilter"
        @toggle-filter="toggleFilter"
      />
      <ReviewView
        v-else
        :payload="payload"
        :indices="filteredIndices"
      />
    </main>

    <!-- Footer -->
    <footer class="footer">
      <div class="footer-inner">
        <span>离线单文件演示版（Vue 3 + ECharts）· 零外部请求 · 数据源同报告批次 <strong class="mono">{{ payload.release }}</strong></span>
        <span>L3 教学展示口径：不含原始申请编号；模拟成本不代表真实放款金额，不用于真实授信</span>
      </div>
    </footer>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from "vue";
import PolicyView from "./views/PolicyView.vue";
import RiskView from "./views/RiskView.vue";
import ReviewView from "./views/ReviewView.vue";
import { filterIndices, fmtInt, loadPayload } from "./utils/metrics.js";

const payload = loadPayload();

const tabs = [
  { key: "policy", step: "01", label: "审批通过率模拟" },
  { key: "risk", step: "02", label: "风险分布与分层下钻" },
  { key: "review", step: "03", label: "模型对照与会审下钻" },
];

const activePage = ref("policy");
const activeFilters = reactive({});

const allIndices = computed(() => {
  if (!payload) return new Int32Array(0);
  return filterIndices(payload, {});
});

const filteredIndices = computed(() => {
  if (!payload) return new Int32Array(0);
  return filterIndices(payload, activeFilters);
});

const filterChips = computed(() => {
  if (!payload) return [];
  return Object.entries(activeFilters)
    .filter(([, idx]) => idx !== null && idx !== undefined)
    .map(([dim, idx]) => ({
      dim,
      dimTitle: payload.dimensions[dim].title,
      label: payload.dimensions[dim].labels[idx],
    }));
});

const hasFilter = computed(() => filterChips.value.length > 0);

function toggleFilter({ dim, idx }) {
  if (activeFilters[dim] === idx) {
    delete activeFilters[dim];
  } else {
    activeFilters[dim] = idx;
  }
}

function removeFilter(dim) {
  delete activeFilters[dim];
}

function clearAllFilters() {
  for (const key of Object.keys(activeFilters)) {
    delete activeFilters[key];
  }
}
</script>

<style scoped>
.empty-state {
  max-width: 520px;
  margin: 120px auto;
  padding: 28px;
  background: #ffffff;
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  text-align: center;
}
</style>
