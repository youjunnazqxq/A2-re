<template>
  <div class="stack-16">
    <!-- Page Header -->
    <div class="page-header">
      <h2 class="page-title">审批通过率与坏账模拟</h2>
      <div class="header-actions">
        <span class="badge badge-navy">推荐模型：{{ model.name }}</span>
        <span class="badge badge-muted num">锁定阈值：{{ model.threshold.toFixed(6) }}</span>
      </div>
    </div>

    <!-- Executive Decision Summary Strip -->
    <div class="card decision-callout">
      <div class="callout-icon">决策要点</div>
      <div class="callout-text">
        在当前观察的 <strong class="num">{{ fmtInt(official.n) }}</strong> 笔申请中，相比「全量通过（被否决）」，报告推荐策略少通过
        <strong class="num">{{ fmtInt(official.rejected) }}</strong> 笔，其中拦截
        <strong class="num text-emerald">{{ fmtInt(official.reject_bad) }}</strong> 笔还款困难申请、误拒
        <strong class="num">{{ fmtInt(official.reject_good) }}</strong> 笔非困难申请；通过组坏账率从
        <strong class="num">{{ fmtPct(official.overall_bad_rate) }}</strong> 降至
        <strong class="num text-emerald">{{ fmtPct(official.bad_rate) }}</strong>，按
        {{ terms.pass_bad_cost }}∶{{ terms.reject_good_cost }} 课堂权重，模拟总成本减少
        <strong class="num text-emerald">{{ fmtInt(official.all_pass_cost - official.cost) }}</strong> 单位。
      </div>
    </div>

    <!-- 5 KPI Cards (Trial / Active View with Official Comparison) -->
    <div class="grid-kpi-5">
      <KpiCard
        label="模拟通过笔数"
        :value="fmtInt(trial.passed)"
        :sub="isDefaultTrial ? `与报告推荐一致（共 ${fmtInt(trial.n)} 笔）` : `报告推荐 ${fmtInt(official.passed)}（${fmtSignedInt(trial.passed - official.passed)}）`"
        :tone="isDefaultTrial ? 'navy' : 'amber'"
        :highlight="!isDefaultTrial"
      />
      <KpiCard
        label="模拟通过率"
        :value="fmtPct(trial.rate)"
        :sub="isDefaultTrial ? `验证上限约束 ${capPct}%，留出仅观察` : `报告推荐 ${fmtPct(official.rate)}（${fmtSignedPctPoints(trial.rate - official.rate)}）`"
        tone="navy"
      />
      <KpiCard
        label="通过的困难申请"
        :value="fmtInt(trial.pass_bad)"
        :sub="isDefaultTrial ? `已拦截 ${fmtInt(trial.reject_bad)} 笔困难申请` : `报告推荐 ${fmtInt(official.pass_bad)}（${fmtSignedInt(trial.pass_bad - official.pass_bad)}）`"
        tone="crimson"
      />
      <KpiCard
        label="通过组坏账率"
        :value="fmtPct(trial.bad_rate)"
        :sub="trial.passed === 0 ? '通过笔数为 0，无有效分母' : `群体基准 ${fmtPct(trial.overall_bad_rate)}`"
        tone="emerald"
      />
      <KpiCard
        label="模拟总成本（单位）"
        :value="fmtInt(trial.cost)"
        :sub="costSubText"
        :tag="`${trialWeight}∶${terms.reject_good_cost}`"
        :tag-class="trialWeight === terms.pass_bad_cost ? 'badge-muted' : 'badge-amber'"
        :tone="trial.cost <= official.cost ? 'emerald' : 'amber'"
      />
    </div>

    <!-- Main Chart + Simulator Control Panel -->
    <div class="grid-policy-main">
      <!-- Tradeoff Curve Chart -->
      <div class="card card-pad">
        <div class="card-header">
          <h3 class="card-title">通过率 — 通过组坏账率取舍曲线</h3>
          <span v-if="hasFilter" class="badge badge-navy">虚线为全体留出对照</span>
        </div>
        <EChartBox :option="curveOption" height="370px" />
      </div>

      <!-- Simulator Controls -->
      <div class="card card-pad controls-panel">
        <div class="card-header">
          <h3 class="card-title">现场试算控制台</h3>
          <button
            class="btn btn-sm"
            type="button"
            :disabled="isDefaultTrial"
            @click="resetTrial"
          >
            恢复推荐
          </button>
        </div>

        <!-- Threshold Slider -->
        <div class="control-group">
          <div class="control-head">
            <label for="threshold-range" class="control-label">审批风险阈值</label>
            <span class="mono control-val">
              {{ trialThreshold < 0 ? "全拒（-1）" : trialThreshold.toFixed(6) }}
            </span>
          </div>
          <input
            id="threshold-range"
            type="range"
            class="slider"
            :min="0"
            :max="sliderSteps.length - 1"
            :value="sliderIndex"
            @input="onSliderInput"
          />
          <div class="slider-scale">
            <span>全拒 (0%)</span>
            <span>推荐 ({{ fmtPct(official.rate, 1) }})</span>
            <span>全过 (100%)</span>
          </div>
          <div class="preset-row">
            <button type="button" class="btn btn-sm" @click="setPreset('reject_all')">全拒</button>
            <button type="button" class="btn btn-sm" @click="setPreset('p60')">通过 ~60%</button>
            <button type="button" class="btn btn-sm btn-primary" @click="setPreset('official')">报告推荐</button>
            <button type="button" class="btn btn-sm" @click="setPreset('p80')">通过 ~80%</button>
            <button type="button" class="btn btn-sm" @click="setPreset('pass_all')">全过</button>
          </div>
        </div>

        <hr class="divider" />

        <!-- Cost Weight Control -->
        <div class="control-group">
          <div class="control-head">
            <label for="cost-weight" class="control-label">困难申请通过成本权重</label>
            <div class="weight-input-wrap">
              <input
                id="cost-weight"
                type="number"
                class="weight-input num"
                min="1"
                max="50"
                step="1"
                :value="trialWeight"
                @input="onWeightInput"
              />
              <span class="weight-unit">∶ {{ terms.reject_good_cost }}</span>
            </div>
          </div>
          <input
            type="range"
            class="slider slider-amber"
            min="1"
            max="30"
            step="1"
            :value="Math.min(30, Math.max(1, trialWeight))"
            @input="onWeightInput"
          />
        </div>

        <div class="formula-box num">
          <div class="formula-line">
            <span>试算当前成本拆分</span>
            <strong>{{ fmtInt(trial.cost) }} 单位</strong>
          </div>
          <div class="formula-sub">
            {{ fmtInt(trial.pass_bad) }} × {{ trialWeight }} + {{ fmtInt(trial.reject_good) }} × {{ terms.reject_good_cost }}
          </div>
        </div>
      </div>
    </div>

    <!-- Side-by-Side Comparison Table -->
    <div class="card card-pad">
      <div class="card-header">
        <h3 class="card-title">三种审批方案并排对照（当前观察样本 {{ fmtInt(official.n) }} 笔）</h3>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>审批方案</th>
              <th class="right">判定阈值</th>
              <th class="right">模拟通过笔数</th>
              <th class="right">模拟通过率</th>
              <th class="right">通过的困难笔数</th>
              <th class="right">未通过非困难笔数</th>
              <th class="right">通过组坏账率</th>
              <th class="right">模拟总成本</th>
            </tr>
          </thead>
          <tbody>
            <tr class="row-official">
              <td>
                <strong>报告推荐策略</strong>
                <span class="badge badge-navy" style="margin-left: 6px">锁定</span>
              </td>
              <td class="right mono">{{ model.threshold.toFixed(6) }}</td>
              <td class="right num"><strong>{{ fmtInt(official.passed) }}</strong></td>
              <td class="right num"><strong>{{ fmtPct(official.rate) }}</strong></td>
              <td class="right num">{{ fmtInt(official.pass_bad) }}</td>
              <td class="right num">{{ fmtInt(official.reject_good) }}</td>
              <td class="right num"><strong>{{ fmtPct(official.bad_rate) }}</strong></td>
              <td class="right num"><strong>{{ fmtInt(official.cost) }}</strong></td>
            </tr>
            <tr :class="{ 'row-trial-active': !isDefaultTrial }">
              <td>
                <strong>现场试算方案</strong>
                <span class="badge" :class="isDefaultTrial ? 'badge-muted' : 'badge-amber'" style="margin-left: 6px">
                  {{ isDefaultTrial ? "同推荐" : `权重 ${trialWeight}∶${terms.reject_good_cost}` }}
                </span>
              </td>
              <td class="right mono">{{ trialThreshold < 0 ? "全拒 (-1)" : trialThreshold.toFixed(6) }}</td>
              <td class="right num">{{ fmtInt(trial.passed) }}</td>
              <td class="right num">{{ fmtPct(trial.rate) }}</td>
              <td class="right num">{{ fmtInt(trial.pass_bad) }}</td>
              <td class="right num">{{ fmtInt(trial.reject_good) }}</td>
              <td class="right num">{{ fmtPct(trial.bad_rate) }}</td>
              <td class="right num"><strong>{{ fmtInt(trial.cost) }}</strong></td>
            </tr>
            <tr class="row-rejected">
              <td>
                全量通过对照
                <span class="badge badge-crimson" style="margin-left: 6px">被否决</span>
              </td>
              <td class="right mono">无门槛</td>
              <td class="right num">{{ fmtInt(official.n) }}</td>
              <td class="right num">{{ official.n > 0 ? "100.00%" : "无有效分母" }}</td>
              <td class="right num">{{ fmtInt(official.total_bad) }}</td>
              <td class="right num">0</td>
              <td class="right num">{{ fmtPct(official.overall_bad_rate) }}</td>
              <td class="right num">{{ fmtInt(official.total_bad * trialWeight) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import EChartBox from "../components/EChartBox.vue";
import KpiCard from "../components/KpiCard.vue";
import {
  buildTradeoffCurve,
  evaluateThreshold,
  fmtInt,
  fmtPct,
  fmtSignedInt,
  fmtSignedPctPoints,
} from "../utils/metrics.js";

const props = defineProps({
  payload: { type: Object, required: true },
  indices: { type: Object, required: true }, // Int32Array
  allIndices: { type: Object, required: true },
  hasFilter: { type: Boolean, default: false },
});

const modelKey = computed(() => props.payload.winner);
const model = computed(() => props.payload.models[modelKey.value]);
const terms = computed(() => props.payload.terms);
const capPct = computed(() =>
  Math.round((terms.value.cap_numerator / terms.value.cap_denominator) * 100)
);

const trialThreshold = ref(model.value.threshold);
const trialWeight = ref(terms.value.pass_bad_cost);

// Precompute full-holdout curve once for reference overlay
const fullCurve = computed(() =>
  buildTradeoffCurve(props.payload, modelKey.value, props.allIndices, 150)
);

// Current observation group curve
const currentCurve = computed(() =>
  buildTradeoffCurve(props.payload, modelKey.value, props.indices, 150)
);

// Build smooth slider steps: -1 (reject all) + sampled curve thresholds + exact locked threshold + max score
const sliderSteps = computed(() => {
  const pts = currentCurve.value.points;
  const set = new Set([-1, model.value.threshold]);
  for (let i = 0; i < pts.length; i++) set.add(pts[i].threshold);
  return Array.from(set).sort((a, b) => a - b);
});

const sliderIndex = computed(() => {
  const steps = sliderSteps.value;
  let best = 0;
  let bestDiff = Infinity;
  for (let i = 0; i < steps.length; i++) {
    const diff = Math.abs(steps[i] - trialThreshold.value);
    if (diff < bestDiff) {
      bestDiff = diff;
      best = i;
    }
  }
  return best;
});

function onSliderInput(e) {
  const idx = Number(e.target.value);
  trialThreshold.value = sliderSteps.value[idx];
}

function onWeightInput(e) {
  const v = Number(e.target.value);
  if (Number.isFinite(v) && v >= 1) {
    trialWeight.value = Math.round(v);
  }
}

function resetTrial() {
  trialThreshold.value = model.value.threshold;
  trialWeight.value = terms.value.pass_bad_cost;
}

function setPreset(kind) {
  const pts = currentCurve.value.points;
  if (kind === "reject_all") {
    trialThreshold.value = -1;
  } else if (kind === "official") {
    trialThreshold.value = model.value.threshold;
  } else if (kind === "pass_all") {
    trialThreshold.value = pts.length ? pts[pts.length - 1].threshold : 1;
  } else if (kind === "p60" || kind === "p80") {
    const targetRate = kind === "p60" ? 0.6 : 0.8;
    let chosen = -1;
    for (let i = 0; i < pts.length; i++) {
      if (pts[i].rate <= targetRate) chosen = pts[i].threshold;
    }
    trialThreshold.value = chosen;
  }
}

const isDefaultTrial = computed(
  () =>
    Math.abs(trialThreshold.value - model.value.threshold) < 1e-12 &&
    trialWeight.value === terms.value.pass_bad_cost
);

const official = computed(() =>
  evaluateThreshold(
    props.payload,
    modelKey.value,
    props.indices,
    model.value.threshold,
    terms.value.pass_bad_cost,
    terms.value.reject_good_cost
  )
);

const trial = computed(() =>
  evaluateThreshold(
    props.payload,
    modelKey.value,
    props.indices,
    trialThreshold.value,
    trialWeight.value,
    terms.value.reject_good_cost
  )
);

const costSubText = computed(() => {
  if (isDefaultTrial.value) {
    return `较全量通过省 ${fmtInt(official.value.all_pass_cost - official.value.cost)} 单位`;
  }
  const diff = trial.value.cost - official.value.cost;
  return `报告推荐（原权重）${fmtInt(official.value.cost)}（${fmtSignedInt(diff)}）`;
});

const curveOption = computed(() => {
  const currPts = currentCurve.value.points.map((p) => [
    +(p.rate * 100).toFixed(2),
    +(p.bad_rate * 100).toFixed(2),
    p.passed,
    p.pass_bad,
    p.threshold,
  ]);
  const fullPts = fullCurve.value.points.map((p) => [
    +(p.rate * 100).toFixed(2),
    +(p.bad_rate * 100).toFixed(2),
  ]);

  const series = [];

  if (props.hasFilter) {
    series.push({
      name: "全体留出对照",
      type: "line",
      data: fullPts,
      showSymbol: false,
      smooth: 0.15,
      lineStyle: { color: "#94a3b8", width: 1.8, type: "dashed" },
      itemStyle: { color: "#94a3b8" },
      z: 1,
    });
  }

  series.push({
    name: props.hasFilter ? "当前群体取舍曲线" : "留出组取舍曲线",
    type: "line",
    data: currPts,
    showSymbol: false,
    smooth: 0.15,
    lineStyle: { color: "#0f2942", width: 2.6 },
    itemStyle: { color: "#0f2942" },
    areaStyle: {
      color: {
        type: "linear",
        x: 0,
        y: 0,
        x2: 0,
        y2: 1,
        colorStops: [
          { offset: 0, color: "rgba(29, 78, 216, 0.14)" },
          { offset: 1, color: "rgba(29, 78, 216, 0.01)" },
        ],
      },
    },
    markLine: {
      silent: true,
      animation: false,
      symbol: "none",
      label: {
        formatter: `${capPct.value}% 验证上限`,
        position: "end",
        rotate: 0,
        distance: 8,
        color: "#64748b",
        fontSize: 11,
      },
      lineStyle: { color: "#94a3b8", type: "dashed", width: 1.2 },
      data: [{ xAxis: capPct.value }],
    },
    z: 2,
  });

  if (official.value.passed > 0) {
    series.push({
      name: "报告推荐策略",
      type: "scatter",
      symbol: "circle",
      symbolSize: 13,
      itemStyle: {
        color: "#0f2942",
        borderColor: "#ffffff",
        borderWidth: 2.5,
      },
      data: [
        [
          +(official.value.rate * 100).toFixed(2),
          +(official.value.bad_rate * 100).toFixed(2),
          official.value.passed,
          official.value.pass_bad,
          official.value.threshold,
        ],
      ],
      z: 5,
    });
  }

  if (trial.value.passed > 0) {
    series.push({
      name: "现场试算位置",
      type: "scatter",
      symbol: "diamond",
      symbolSize: 14,
      itemStyle: {
        color: "#d97706",
        borderColor: "#ffffff",
        borderWidth: 2,
      },
      data: [
        [
          +(trial.value.rate * 100).toFixed(2),
          +(trial.value.bad_rate * 100).toFixed(2),
          trial.value.passed,
          trial.value.pass_bad,
          trial.value.threshold,
        ],
      ],
      z: 6,
    });
  }

  const allY = currPts.map((p) => p[1]).concat(props.hasFilter ? fullPts.map((p) => p[1]) : []);
  const maxY = allY.length ? Math.max(...allY) : 10;
  const yAxisMax = Math.max(10, Math.ceil((maxY + 0.5) / 2) * 2);

  return {
    animation: false,
    grid: { left: 56, right: 24, top: 56, bottom: 44 },
    legend: {
      top: 2,
      right: 8,
      textStyle: { color: "#475569", fontSize: 12 },
    },
    tooltip: {
      trigger: "item",
      backgroundColor: "rgba(15, 23, 42, 0.94)",
      borderWidth: 0,
      textStyle: { color: "#f8fafc", fontSize: 12 },
      formatter: (p) => {
        const d = p.data;
        if (!Array.isArray(d)) return "";
        const extra =
          d.length >= 5
            ? `<br/>通过笔数：${fmtInt(d[2])} 笔（困难 ${fmtInt(d[3])} 笔）<br/>对应阈值：${Number(d[4]).toFixed(5)}`
            : "";
        return `<strong>${p.seriesName}</strong><br/>模拟通过率：${d[0]}%<br/>通过组坏账率：${d[1]}%${extra}`;
      },
    },
    xAxis: {
      type: "value",
      name: "模拟通过率 (%)",
      nameLocation: "middle",
      nameGap: 28,
      min: 0,
      max: 100,
      nameTextStyle: { color: "#475569", fontSize: 12, fontWeight: 600 },
      axisLabel: { color: "#64748b", formatter: "{value}%" },
      splitLine: { lineStyle: { color: "#f1f5f9" } },
    },
    yAxis: {
      type: "value",
      name: "通过组坏账率 (%)",
      nameTextStyle: { color: "#475569", fontSize: 12, fontWeight: 600 },
      min: 0,
      max: yAxisMax,
      axisLabel: { color: "#64748b", formatter: "{value}%" },
      splitLine: { lineStyle: { color: "#f1f5f9" } },
    },
    series,
  };
});

watch(modelKey, () => resetTrial());
</script>

<style scoped>
.header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.decision-callout {
  padding: 14px 18px;
  display: flex;
  align-items: flex-start;
  gap: 12px;
  background: linear-gradient(90deg, #f8fbff 0%, #ffffff 100%);
  border-left: 4px solid var(--navy);
}

.callout-icon {
  flex-shrink: 0;
  font-size: 11px;
  font-weight: 700;
  padding: 3px 8px;
  border-radius: 6px;
  background: var(--navy);
  color: #ffffff;
  margin-top: 2px;
}

.callout-text {
  font-size: 13.5px;
  color: var(--ink-secondary);
  line-height: 1.65;
}

.text-emerald {
  color: var(--emerald);
}

.controls-panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.control-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.control-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.control-label {
  font-size: 13px;
  font-weight: 700;
  color: var(--ink-primary);
}

.control-val {
  font-size: 13px;
  font-weight: 700;
  color: var(--accent);
  background: var(--accent-soft);
  padding: 2px 8px;
  border-radius: 6px;
}

.slider {
  width: 100%;
  accent-color: var(--navy);
  cursor: pointer;
}

.slider-amber {
  accent-color: var(--amber);
}

.slider-scale {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  color: var(--ink-muted);
}

.preset-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 4px;
}

.divider {
  border: none;
  border-top: 1px solid var(--border);
  margin: 2px 0;
}

.weight-input-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
}

.weight-input {
  width: 64px;
  padding: 4px 8px;
  border: 1px solid var(--border-strong);
  border-radius: 6px;
  font-size: 13px;
  font-weight: 700;
  text-align: right;
  color: var(--ink-primary);
}

.weight-unit {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-muted);
}

.control-hint {
  margin: 0;
  font-size: 12px;
  color: var(--ink-muted);
  line-height: 1.5;
}

.formula-box {
  background: var(--bg-subtle);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 10px 12px;
}

.formula-line {
  display: flex;
  justify-content: space-between;
  font-size: 13px;
  color: var(--navy);
}

.formula-sub {
  font-size: 12px;
  color: var(--ink-muted);
  margin-top: 3px;
}

.row-official {
  background: #f8fbff;
}

.row-trial-active {
  background: #fffdf5;
}

.row-rejected td {
  color: var(--ink-muted);
}
</style>
