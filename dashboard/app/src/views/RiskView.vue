<template>
  <div class="stack-16">
    <!-- Page Header -->
    <div class="page-header">
      <h2 class="page-title">风险分布与人群分层下钻</h2>
      <span class="badge badge-navy">样本口径：最终留出组（独立于全量画像）</span>
    </div>

    <!-- Current Observation Group Summary Cards -->
    <div class="grid-kpi-4">
      <KpiCard
        label="当前观察申请数"
        :value="fmtInt(summary.n)"
        :sub="`占最终留出组 ${fmtPct(summary.n / payload.columns.n)}`"
        tone="navy"
      />
      <KpiCard
        label="实际还款困难笔数"
        :value="fmtInt(summary.total_bad)"
        :sub="`全体留出共 ${fmtInt(payload.split.holdout.bad)} 笔`"
        tone="crimson"
      />
      <KpiCard
        label="实际还款困难率"
        :value="fmtPct(summary.overall_bad_rate)"
        :sub="`Wilson 95% 区间：${ciText}`"
        tone="amber"
      />
      <KpiCard
        label="锁定阈值模拟表现"
        :value="fmtPct(summary.rate)"
        :sub="`通过组坏账率 ${fmtPct(summary.bad_rate)}（阈值不变）`"
        tone="emerald"
      />
    </div>

    <!-- Risk Score Histogram -->
    <div class="card card-pad">
      <div class="card-header">
        <h3 class="card-title">风险评分分布（{{ model.name }}）</h3>
        <span v-if="hasFilter" class="badge badge-navy">灰柱为全体留出分布对照</span>
      </div>
      <EChartBox :option="histOption" height="310px" />
    </div>

    <!-- Segmentation Chart + Drilldown Table -->
    <div class="card card-pad">
      <div class="card-header">
        <h3 class="card-title">分层还款困难率与样本量（点击下钻）</h3>
        <div class="segmented" role="tablist">
          <button
            v-for="key in dimKeys"
            :key="key"
            type="button"
            :class="{ active: activeDim === key }"
            @click="activeDim = key"
          >
            {{ payload.dimensions[key].title }}
          </button>
        </div>
      </div>

      <div class="grid-2 seg-grid">
        <div>
          <EChartBox
            :option="segChartOption"
            :height="activeDim === 'job' ? '440px' : '320px'"
            @chart-click="onBarClick"
          />
        </div>

        <div class="table-wrap seg-table-box">
          <table class="data-table">
            <thead>
              <tr>
                <th>{{ payload.dimensions[activeDim].title }}组别</th>
                <th class="right">申请数</th>
                <th class="right">困难数</th>
                <th class="right">困难率</th>
                <th class="right">Wilson 95% 区间</th>
                <th class="right">锁定通过率</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="row in dimRows"
                :key="row.label"
                class="clickable"
                :class="{ 'selected-row': activeFilters[activeDim] === row.idx }"
                @click="toggleGroup(row.idx)"
              >
                <td>
                  <strong>{{ row.label }}</strong>
                  <span
                    v-if="activeFilters[activeDim] === row.idx"
                    class="badge badge-navy"
                    style="margin-left: 6px"
                  >
                    已选
                  </span>
                </td>
                <td class="right num">{{ fmtInt(row.n) }}</td>
                <td class="right num">{{ fmtInt(row.bad) }}</td>
                <td class="right num"><strong>{{ fmtPct(row.rate) }}</strong></td>
                <td class="right num">{{ fmtPct(row.lo) }}–{{ fmtPct(row.hi) }}</td>
                <td class="right num">{{ fmtPct(row.pass_rate) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue";
import EChartBox from "../components/EChartBox.vue";
import KpiCard from "../components/KpiCard.vue";
import {
  buildRiskHistogram,
  evaluateThreshold,
  filterIndices,
  fmtInt,
  fmtPct,
  summarizeDimension,
  wilsonCI,
} from "../utils/metrics.js";

const props = defineProps({
  payload: { type: Object, required: true },
  indices: { type: Object, required: true },
  activeFilters: { type: Object, required: true },
  hasFilter: { type: Boolean, default: false },
});

const emit = defineEmits(["toggle-filter"]);

const dimKeys = ["income", "external", "bureau", "job"];
const activeDim = ref("income");

const modelKey = computed(() => props.payload.winner);
const model = computed(() => props.payload.models[modelKey.value]);
const terms = computed(() => props.payload.terms);

const summary = computed(() =>
  evaluateThreshold(
    props.payload,
    modelKey.value,
    props.indices,
    model.value.threshold,
    terms.value.pass_bad_cost,
    terms.value.reject_good_cost
  )
);

const ciText = computed(() => {
  const { lo, hi } = wilsonCI(summary.value.total_bad, summary.value.n);
  if (lo === null) return "无有效分母";
  return `${fmtPct(lo)}–${fmtPct(hi)}`;
});

// For the segmentation breakdown of activeDim, apply all OTHER active filters so user can easily switch within activeDim!
const dimBaseIndices = computed(() => {
  const otherFilters = { ...props.activeFilters };
  delete otherFilters[activeDim.value];
  return filterIndices(props.payload, otherFilters);
});

const dimRows = computed(() => {
  const rows = summarizeDimension(
    props.payload,
    activeDim.value,
    dimBaseIndices.value,
    modelKey.value,
    model.value.threshold
  );
  if (activeDim.value === "job") {
    return [...rows].sort((a, b) => b.rate - a.rate);
  }
  return rows;
});

function toggleGroup(idx) {
  emit("toggle-filter", { dim: activeDim.value, idx });
}

function onBarClick(params) {
  if (typeof params.dataIndex === "number" && dimRows.value[params.dataIndex]) {
    toggleGroup(dimRows.value[params.dataIndex].idx);
  }
}

const histData = computed(() =>
  buildRiskHistogram(props.payload, modelKey.value, props.indices, 24)
);

const histOption = computed(() => {
  const h = histData.value;
  const thresholdBin = Math.min(h.labels.length - 1, Math.floor(model.value.threshold / h.width));
  const series = [];

  if (props.hasFilter) {
    series.push({
      name: "全体留出占比 (%)",
      type: "bar",
      data: h.baseShare,
      barGap: "-100%",
      itemStyle: { color: "rgba(148, 163, 184, 0.30)", borderRadius: [3, 3, 0, 0] },
      z: 1,
    });
  }

  series.push({
    name: props.hasFilter ? "当前群体占比 (%)" : "申请占比 (%)",
    type: "bar",
    data: h.currShare,
    itemStyle: {
      color: (params) => (params.dataIndex <= thresholdBin ? "#1e3a5f" : "#d97706"),
      borderRadius: [3, 3, 0, 0],
    },
    markLine: {
      silent: true,
      symbol: "none",
      label: {
        formatter: `锁定阈值 ${model.value.threshold.toFixed(3)}`,
        position: "end",
        rotate: 0,
        distance: 6,
        color: "#0f2942",
        fontSize: 11,
        fontWeight: 600,
      },
      lineStyle: { color: "#0f2942", type: "dashed", width: 1.5 },
      data: [{ xAxis: thresholdBin }],
    },
    z: 2,
  });

  series.push({
    name: "分段困难率 (%)",
    type: "line",
    yAxisIndex: 1,
    data: h.binBadRate,
    smooth: 0.2,
    symbolSize: 5,
    lineStyle: { color: "#be123c", width: 2 },
    itemStyle: { color: "#be123c" },
    z: 4,
  });

  return {
    animationDuration: 260,
    grid: { left: 54, right: 58, top: 54, bottom: 42 },
    legend: { top: 2, left: "center", textStyle: { color: "#475569", fontSize: 12 } },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      backgroundColor: "rgba(15, 23, 42, 0.94)",
      borderWidth: 0,
      textStyle: { color: "#f8fafc", fontSize: 12 },
    },
    xAxis: {
      type: "category",
      data: h.labels,
      axisLabel: { color: "#64748b", fontSize: 11, interval: 2 },
      axisLine: { lineStyle: { color: "#cbd5e1" } },
    },
    yAxis: [
      {
        type: "value",
        name: "样本占比 (%)",
        nameTextStyle: { color: "#475569", fontSize: 11 },
        axisLabel: { color: "#64748b", formatter: "{value}%" },
        splitLine: { lineStyle: { color: "#f1f5f9" } },
      },
      {
        type: "value",
        name: "实际困难率 (%)",
        nameTextStyle: { color: "#be123c", fontSize: 11 },
        axisLabel: { color: "#be123c", formatter: "{value}%" },
        splitLine: { show: false },
      },
    ],
    series,
  };
});

const segChartOption = computed(() => {
  const rows = dimRows.value;
  const isHorizontal = activeDim.value === "job";
  const selectedIdx = props.activeFilters[activeDim.value];

  const categories = rows.map((r) => r.label);
  const barData = rows.map((r) => ({
    value: +(r.rate * 100).toFixed(2),
    itemStyle: {
      color:
        selectedIdx === undefined || selectedIdx === null
          ? "#1d4ed8"
          : selectedIdx === r.idx
          ? "#0f2942"
          : "#cbd5e1",
      borderRadius: isHorizontal ? [0, 4, 4, 0] : [4, 4, 0, 0],
    },
  }));

  const errorData = rows.map((r, i) => [
    i,
    +(r.lo * 100).toFixed(2),
    +(r.hi * 100).toFixed(2),
  ]);

  const errorSeries = {
    name: "Wilson 95% 区间",
    type: "custom",
    silent: true,
    renderItem: (_, api) => {
      const idx = api.value(0);
      const lo = api.value(1);
      const hi = api.value(2);
      const lowPt = isHorizontal ? api.coord([lo, idx]) : api.coord([idx, lo]);
      const highPt = isHorizontal ? api.coord([hi, idx]) : api.coord([idx, hi]);
      const cap = 4;
      const children = isHorizontal
        ? [
            { type: "line", shape: { x1: lowPt[0], y1: lowPt[1], x2: highPt[0], y2: highPt[1] } },
            { type: "line", shape: { x1: lowPt[0], y1: lowPt[1] - cap, x2: lowPt[0], y2: lowPt[1] + cap } },
            { type: "line", shape: { x1: highPt[0], y1: highPt[1] - cap, x2: highPt[0], y2: highPt[1] + cap } },
          ]
        : [
            { type: "line", shape: { x1: lowPt[0], y1: lowPt[1], x2: highPt[0], y2: highPt[1] } },
            { type: "line", shape: { x1: lowPt[0] - cap, y1: lowPt[1], x2: lowPt[0] + cap, y2: lowPt[1] } },
            { type: "line", shape: { x1: highPt[0] - cap, y1: highPt[1], x2: highPt[0] + cap, y2: highPt[1] } },
          ];
      return {
        type: "group",
        children: children.map((c) => ({
          ...c,
          style: { stroke: "#0f172a", lineWidth: 1.5 },
        })),
      };
    },
    data: errorData,
    z: 5,
  };

  return {
    animationDuration: 240,
    grid: isHorizontal
      ? { left: 132, right: 28, top: 18, bottom: 32 }
      : { left: 52, right: 20, top: 38, bottom: 44 },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      backgroundColor: "rgba(15, 23, 42, 0.94)",
      borderWidth: 0,
      textStyle: { color: "#f8fafc", fontSize: 12 },
      formatter: (list) => {
        const i = list[0]?.dataIndex;
        const r = rows[i];
        if (!r) return "";
        return (
          `<strong>${r.label}</strong><br/>` +
          `样本量：${fmtInt(r.n)} 笔（困难 ${fmtInt(r.bad)} 笔）<br/>` +
          `还款困难率：${fmtPct(r.rate)}<br/>` +
          `Wilson 95% 区间：${fmtPct(r.lo)} – ${fmtPct(r.hi)}<br/>` +
          `锁定阈值通过率：${fmtPct(r.pass_rate)}`
        );
      },
    },
    xAxis: isHorizontal
      ? {
          type: "value",
          axisLabel: { color: "#64748b", formatter: "{value}%" },
          splitLine: { lineStyle: { color: "#f1f5f9" } },
        }
      : {
          type: "category",
          data: categories,
          axisLabel: { color: "#334155", fontSize: 12, interval: 0 },
          axisLine: { lineStyle: { color: "#cbd5e1" } },
        },
    yAxis: isHorizontal
      ? {
          type: "category",
          data: categories,
          inverse: true,
          axisLabel: { color: "#334155", fontSize: 11 },
          axisLine: { lineStyle: { color: "#cbd5e1" } },
        }
      : {
          type: "value",
          name: "还款困难率 (%)",
          nameTextStyle: { color: "#475569", fontSize: 11 },
          axisLabel: { color: "#64748b", formatter: "{value}%" },
          splitLine: { lineStyle: { color: "#f1f5f9" } },
        },
    series: [
      {
        name: "还款困难率 (%)",
        type: "bar",
        barMaxWidth: isHorizontal ? 16 : 44,
        cursor: "pointer",
        data: barData,
      },
      errorSeries,
    ],
  };
});
</script>

<style scoped>
.seg-grid {
  align-items: start;
}

.seg-table-box {
  max-height: 450px;
  overflow-y: auto;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
}

.chart-tip {
  margin: 6px 0 0;
  font-size: 12px;
  color: var(--ink-muted);
}
</style>
