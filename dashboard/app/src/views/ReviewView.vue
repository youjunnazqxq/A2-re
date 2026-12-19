<template>
  <div class="stack-16">
    <!-- Page Header -->
    <div class="page-header">
      <h2 class="page-title">模型对照与会审下钻</h2>
      <span class="badge" :class="winnerModel.auc >= 0.78 ? 'badge-emerald' : 'badge-amber'">
        课程 AUC 基准 0.78：{{ winnerModel.name }}{{ winnerModel.auc >= 0.78 ? "已达标" : "未达标" }}（{{ winnerModel.auc.toFixed(4) }}）
      </span>
    </div>

    <!-- Unified Model Comparison Panel (Headline + Clickable VS Header + Butterfly Bars) -->
    <div class="card compare-panel">
      <!-- Top Headline Summary Banner -->
      <div class="compare-banner">
        <div class="banner-lead">
          <span class="banner-tag">核心结论</span>
          <span class="banner-summary">
            <strong>{{ historyModel.name }}</strong>较{{ baselineModel.name }}全面占优：
          </span>
        </div>
        <div class="banner-pills num">
          <span class="pill pill-emerald">
            AUC {{ fmtSignedDec(aucDelta, 4) }}{{ historyModel.auc >= 0.78 ? "（已达标）" : "" }}
          </span>
          <span class="pill pill-accent">
            KS {{ fmtSignedDec(ksDelta, 4) }}
          </span>
          <span class="pill pill-emerald">
            成本 {{ fmtSignedInt(costDelta) }}（{{ fmtSignedPct(costDeltaPct) }}）
          </span>
        </div>
      </div>

      <!-- Clickable Two-Side Model Switcher Header -->
      <div class="compare-header">
        <button
          type="button"
          class="model-card side-head side-left"
          :class="{ active: activeModel === 'history' }"
          @click="selectModel('history')"
        >
          <div class="side-title-row">
            <span class="badge" :class="payload.winner === 'history' ? 'badge-emerald' : 'badge-muted'">
              {{ payload.winner === "history" ? "报告推荐" : "基线对照" }}
            </span>
            <h3 class="card-title">{{ historyModel.name }}</h3>
          </div>
          <p class="card-subtitle num" :title="`拟合 ${historyModel.fit_seconds.toFixed(2)} 秒 · 精确阈值 ${historyModel.threshold.toFixed(6)}`">
            {{ historyModel.features }} 特征 · {{ historyModel.trees }} 棵树 · 拟合 {{ historyModel.fit_seconds.toFixed(1) }}s · 阈值 {{ historyModel.threshold.toFixed(4) }}
          </p>
          <span class="sr-only">AUC {{ historyModel.auc.toFixed(6) }} KS {{ historyModel.ks.toFixed(6) }}</span>
        </button>

        <div class="vs-divider" aria-hidden="true">VS</div>

        <button
          type="button"
          class="model-card side-head side-right"
          :class="{ active: activeModel === 'baseline' }"
          @click="selectModel('baseline')"
        >
          <div class="side-title-row">
            <h3 class="card-title">{{ baselineModel.name }}</h3>
            <span class="badge" :class="payload.winner === 'baseline' ? 'badge-emerald' : 'badge-muted'">
              {{ payload.winner === "baseline" ? "报告推荐" : "基线对照" }}
            </span>
          </div>
          <p class="card-subtitle num" :title="`拟合 ${baselineModel.fit_seconds.toFixed(2)} 秒 · 精确阈值 ${baselineModel.threshold.toFixed(6)}`">
            {{ baselineModel.features }} 特征 · {{ baselineModel.trees }} 棵树 · 拟合 {{ baselineModel.fit_seconds.toFixed(2) }}s · 阈值 {{ baselineModel.threshold.toFixed(4) }}
          </p>
          <span class="sr-only">AUC {{ baselineModel.auc.toFixed(6) }} KS {{ baselineModel.ks.toFixed(6) }}</span>
        </button>
      </div>

      <!-- Symmetric Butterfly Comparison Bars -->
      <div class="butterfly-body">
        <div
          v-for="row in comparisonRows"
          :key="row.key"
          class="bf-row num"
          :title="row.tooltip"
        >
          <!-- Left Bar: Engineered Model -->
          <div
            class="bf-side bf-left"
            :class="{ dimmed: activeModel !== 'history' }"
            @click="selectModel('history')"
          >
            <strong class="bf-val">{{ row.historyText }}</strong>
            <div class="bf-track bf-track-left">
              <div
                class="bf-bar bf-bar-left"
                :class="row.historyTone"
                :style="{ width: `${row.historyPct}%` }"
              >
                <span class="bf-delta">{{ row.deltaText }}</span>
              </div>
            </div>
          </div>

          <!-- Center Metric Label -->
          <div class="bf-center">
            <div class="bf-label">{{ row.label }}</div>
            <div class="bf-hint">{{ row.hint }}</div>
          </div>

          <!-- Right Bar: Baseline Model -->
          <div
            class="bf-side bf-right"
            :class="{ dimmed: activeModel !== 'baseline' }"
            @click="selectModel('baseline')"
          >
            <div class="bf-track bf-track-right">
              <div
                class="bf-bar bf-bar-right"
                :style="{ width: `${row.baselinePct}%` }"
              ></div>
            </div>
            <strong class="bf-val">{{ row.baselineText }}</strong>
          </div>
        </div>
      </div>
    </div>

    <!-- Interactive 2x2 Confusion Matrix -->
    <div class="card card-pad">
      <div class="card-header">
        <h3 class="card-title">业务阈值混淆矩阵（{{ currentModel.name }} · 当前观察 {{ fmtInt(evalResult.n) }} 笔）</h3>
        <div class="matrix-actions">
          <button
            type="button"
            class="btn btn-sm"
            :class="{ 'btn-primary': activeSlice === 'all' }"
            @click="setSlice('all')"
          >
            全部 ({{ fmtInt(evalResult.n) }})
          </button>
          <button
            type="button"
            class="btn btn-sm"
            :class="{ 'btn-primary': activeSlice === 'review' }"
            @click="setSlice('review')"
          >
            模拟会审名单 ({{ fmtInt(evalResult.rejected) }})
          </button>
        </div>
      </div>

      <div class="matrix-grid num">
        <!-- Header Row -->
        <div class="matrix-corner">模拟审批 \ 实际标签</div>
        <div class="matrix-col-head">
          实际标签 0（未标记困难 · {{ fmtInt(matrixStats.totalGood) }}）
        </div>
        <div class="matrix-col-head">
          实际标签 1（出现还款困难 · {{ fmtInt(evalResult.total_bad) }}）
        </div>
        <div class="matrix-col-head">行汇总指标</div>

        <!-- Row 1: Pass -->
        <div class="matrix-row-head">
          <strong>模拟通过</strong>
          <span>分数 ≤ {{ currentModel.threshold.toFixed(4) }}</span>
          <span class="row-head-count text-emerald">
            {{ fmtInt(evalResult.passed) }} 笔（{{ fmtPct(evalResult.rate, 1) }}）
          </span>
        </div>

        <button
          type="button"
          class="matrix-cell tone-pass-good"
          :class="{ selected: activeSlice === 'pass_good' }"
          @click="setSlice('pass_good')"
        >
          <div class="cell-head">
            <span class="cell-title">通过 · 标签 0（正常通过）</span>
            <span class="cell-share">{{ fmtPct(matrixStats.passGoodShare) }}</span>
          </div>
          <div class="cell-num num">{{ fmtInt(evalResult.pass_good) }}</div>
          <div class="cell-bar-track">
            <div class="cell-bar bar-emerald" :style="{ width: `${matrixStats.passGoodBar}%` }"></div>
          </div>
          <div class="cell-pct">占通过组 {{ fmtPct(matrixStats.passGoodInPass) }} · 安全放款</div>
        </button>

        <button
          type="button"
          class="matrix-cell tone-pass-bad"
          :class="{ selected: activeSlice === 'pass_bad' }"
          @click="setSlice('pass_bad')"
        >
          <div class="cell-head">
            <span class="cell-title">通过 · 标签 1（漏拦坏账）</span>
            <span class="cell-pill pill-crimson">
              成本 {{ fmtInt(matrixStats.passBadCost) }}（{{ fmtPct(matrixStats.passBadCostShare, 1) }}）
            </span>
          </div>
          <div class="cell-num num">{{ fmtInt(evalResult.pass_bad) }}</div>
          <div class="cell-bar-track">
            <div class="cell-bar bar-crimson" :style="{ width: `${matrixStats.passBadBar}%` }"></div>
          </div>
          <div class="cell-pct">
            单位权重 × {{ terms.pass_bad_cost }} · 占全体 {{ fmtPct(matrixStats.passBadShare) }}
          </div>
        </button>

        <div class="matrix-margin-card">
          <span class="margin-label">通过组坏账率</span>
          <strong class="margin-val text-emerald">{{ fmtPct(evalResult.bad_rate) }}</strong>
          <span class="margin-sub">{{ matrixStats.badRateDropText }}</span>
        </div>

        <!-- Row 2: Reject / Review -->
        <div class="matrix-row-head">
          <strong>未通过（会审）</strong>
          <span>分数 &gt; {{ currentModel.threshold.toFixed(4) }}</span>
          <span class="row-head-count text-amber">
            {{ fmtInt(evalResult.rejected) }} 笔（{{ fmtPct(matrixStats.rejectRate, 1) }}）
          </span>
        </div>

        <button
          type="button"
          class="matrix-cell tone-reject-good"
          :class="{ selected: activeSlice === 'reject_good' }"
          @click="setSlice('reject_good')"
        >
          <div class="cell-head">
            <span class="cell-title">未通过 · 标签 0（误拒正常）</span>
            <span class="cell-pill pill-amber">
              成本 {{ fmtInt(matrixStats.rejectGoodCost) }}（{{ fmtPct(matrixStats.rejectGoodCostShare, 1) }}）
            </span>
          </div>
          <div class="cell-num num">{{ fmtInt(evalResult.reject_good) }}</div>
          <div class="cell-bar-track">
            <div class="cell-bar bar-amber" :style="{ width: `${matrixStats.rejectGoodBar}%` }"></div>
          </div>
          <div class="cell-pct">
            单位权重 × {{ terms.reject_good_cost }} · 占全体 {{ fmtPct(matrixStats.rejectGoodShare) }}
          </div>
        </button>

        <button
          type="button"
          class="matrix-cell tone-reject-bad"
          :class="{ selected: activeSlice === 'reject_bad' }"
          @click="setSlice('reject_bad')"
        >
          <div class="cell-head">
            <span class="cell-title">未通过 · 标签 1（成功拦截）</span>
            <span class="cell-pill pill-accent">
              拦截 {{ fmtPct(matrixStats.badRecall, 1) }} 坏账
            </span>
          </div>
          <div class="cell-num num">{{ fmtInt(evalResult.reject_bad) }}</div>
          <div class="cell-bar-track">
            <div class="cell-bar bar-accent" :style="{ width: `${matrixStats.rejectBadBar}%` }"></div>
          </div>
          <div class="cell-pct">
            占全体 {{ fmtPct(matrixStats.rejectBadShare) }} · 占会审 {{ fmtPct(matrixStats.reviewPrecision) }}
          </div>
        </button>

        <div class="matrix-margin-card">
          <span class="margin-label">会审风险命中率</span>
          <strong class="margin-val text-accent">{{ fmtPct(matrixStats.reviewPrecision) }}</strong>
          <span class="margin-sub">{{ matrixStats.riskLiftText }}</span>
        </div>

        <!-- Footer Summary Row -->
        <div class="matrix-foot-label">列汇总指标</div>
        <div class="matrix-foot-cell">
          <span class="foot-title">正常客户通过率</span>
          <strong class="foot-val">
            {{ fmtPct(matrixStats.goodPassRate) }}
            <span class="foot-frac">（{{ fmtInt(evalResult.pass_good) }} / {{ fmtInt(matrixStats.totalGood) }}）</span>
          </strong>
        </div>
        <div class="matrix-foot-cell">
          <span class="foot-title">困难申请总拦截率</span>
          <strong class="foot-val text-accent">
            {{ fmtPct(matrixStats.badRecall) }}
            <span class="foot-frac">（{{ fmtInt(evalResult.reject_bad) }} / {{ fmtInt(evalResult.total_bad) }}）</span>
          </strong>
        </div>
        <div class="matrix-foot-cost">
          <span class="foot-title">模拟总成本</span>
          <strong class="foot-val">{{ fmtInt(evalResult.cost) }}</strong>
        </div>
      </div>
    </div>

    <!-- Paginated Application Drilldown List -->
    <div class="card card-pad">
      <div class="card-header">
        <h3 class="card-title">
          {{ sliceLabel }}
          <span class="badge badge-navy" style="margin-left: 6px">共 {{ fmtInt(sliceIndices.length) }} 笔</span>
        </h3>
        <div class="list-tools">
          <input
            v-model.trim="searchRef"
            type="text"
            class="search-input mono"
            placeholder="搜索流水号，如 A2-00012"
          />
          <select v-model="sortOrder" class="sort-select">
            <option value="score_desc">按风险分数降序</option>
            <option value="score_asc">按风险分数升序</option>
            <option value="ref_asc">按流水号升序</option>
          </select>
        </div>
      </div>

      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>流水号</th>
              <th class="right">风险分数</th>
              <th>模拟审批</th>
              <th>收入分层</th>
              <th>外部评分</th>
              <th class="right">可见征信账户</th>
              <th>事后回看标签</th>
              <th class="right">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="item in pagedRows"
              :key="item.ref"
              class="clickable"
              @click="openDetail(item.rowIndex)"
            >
              <td class="mono"><strong>{{ item.ref }}</strong></td>
              <td class="right mono">{{ item.score.toFixed(6) }}</td>
              <td>
                <span class="badge" :class="item.passed ? 'badge-emerald' : 'badge-amber'">
                  {{ item.passed ? "通过" : "未通过" }}
                </span>
              </td>
              <td>{{ item.groups.income }}</td>
              <td>{{ item.groups.external }}</td>
              <td class="right num">
                {{ item.facts.bureau_account_n === null ? "未知" : `${item.facts.bureau_account_n} 个` }}
              </td>
              <td>
                <span class="badge" :class="item.actual === 1 ? 'badge-crimson' : 'badge-muted'">
                  标签 {{ item.actual }}
                </span>
              </td>
              <td class="right">
                <button type="button" class="btn btn-ghost btn-sm" @click.stop="openDetail(item.rowIndex)">
                  核对详情 →
                </button>
              </td>
            </tr>
            <tr v-if="pagedRows.length === 0">
              <td colspan="8" style="text-align: center; padding: 28px; color: var(--ink-muted)">
                当前筛选条件下无匹配申请。
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="pager">
        <span class="pager-info num">
          第 {{ page }} / {{ totalPages }} 页 · 显示 {{ pagedRows.length }} 条，共 {{ fmtInt(sortedFilteredIndices.length) }} 笔
        </span>
        <div class="pager-btns">
          <button type="button" class="btn btn-sm" :disabled="page <= 1" @click="page = 1">首页</button>
          <button type="button" class="btn btn-sm" :disabled="page <= 1" @click="page--">上一页</button>
          <button type="button" class="btn btn-sm" :disabled="page >= totalPages" @click="page++">下一页</button>
          <button type="button" class="btn btn-sm" :disabled="page >= totalPages" @click="page = totalPages">末页</button>
        </div>
      </div>
    </div>

    <!-- Single Application Detail Drawer -->
    <DetailDrawer
      :detail="selectedDetail"
      :model-name="currentModel.name"
      :dimensions="payload.dimensions"
      @close="selectedRowIndex = null"
    />
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import DetailDrawer from "../components/DetailDrawer.vue";
import { evaluateThreshold, fmtInt, fmtPct, fmtSignedInt, getRowDetail } from "../utils/metrics.js";

const props = defineProps({
  payload: { type: Object, required: true },
  indices: { type: Object, required: true },
});

const activeModel = ref(props.payload.winner);
const activeSlice = ref("review"); // default to simulated review list for immediate business relevance
const searchRef = ref("");
const sortOrder = ref("score_desc");
const page = ref(1);
const pageSize = 15;
const selectedRowIndex = ref(null);

const currentModel = computed(() => props.payload.models[activeModel.value]);
const winnerModel = computed(() => props.payload.models[props.payload.winner]);
const historyModel = computed(() => props.payload.models.history);
const baselineModel = computed(() => props.payload.models.baseline);
const terms = computed(() => props.payload.terms);

const aucDelta = computed(() => historyModel.value.auc - baselineModel.value.auc);
const ksDelta = computed(() => historyModel.value.ks - baselineModel.value.ks);
const costDelta = computed(() => historyModel.value.outcome.cost - baselineModel.value.outcome.cost);
const costDeltaPct = computed(() =>
  baselineModel.value.outcome.cost ? (costDelta.value / baselineModel.value.outcome.cost) * 100 : 0
);

function fmtSignedDec(v, digits = 4) {
  const sign = v > 0 ? "+" : "";
  return `${sign}${v.toFixed(digits)}`;
}

function fmtSignedPct(v) {
  const sign = v > 0 ? "+" : "";
  return `${sign}${v.toFixed(1)}%`;
}

function clampBarPct(val, min, max) {
  const raw = ((val - min) / (max - min)) * 100;
  return Math.max(26, Math.min(96, Math.round(raw)));
}

const comparisonRows = computed(() => {
  const h = historyModel.value;
  const b = baselineModel.value;
  const maxCost = Math.max(h.outcome.cost, b.outcome.cost, 1);
  const costMin = Math.min(h.outcome.cost, b.outcome.cost) * 0.55;
  const costMax = maxCost * 1.08;

  return [
    {
      key: "auc",
      label: "留出 AUC",
      hint: "0.78 达标",
      historyText: h.auc.toFixed(4),
      baselineText: b.auc.toFixed(4),
      historyPct: clampBarPct(h.auc, 0.68, 0.81),
      baselinePct: clampBarPct(b.auc, 0.68, 0.81),
      deltaText: fmtSignedDec(aucDelta.value, 4),
      historyTone: "tone-emerald",
      tooltip: `最终留出 AUC｜${h.name}：${h.auc.toFixed(6)} vs ${b.name}：${b.auc.toFixed(6)}`,
    },
    {
      key: "ks",
      label: "留出 KS",
      hint: "越高越好",
      historyText: h.ks.toFixed(4),
      baselineText: b.ks.toFixed(4),
      historyPct: clampBarPct(h.ks, 0.24, 0.48),
      baselinePct: clampBarPct(b.ks, 0.24, 0.48),
      deltaText: fmtSignedDec(ksDelta.value, 4),
      historyTone: "tone-emerald",
      tooltip: `最终留出 KS｜${h.name}：${h.ks.toFixed(6)} vs ${b.name}：${b.ks.toFixed(6)}`,
    },
    {
      key: "cost",
      label: "模拟总成本",
      hint: "越低越好",
      historyText: fmtInt(h.outcome.cost),
      baselineText: fmtInt(b.outcome.cost),
      historyPct: clampBarPct(h.outcome.cost, costMin, costMax),
      baselinePct: clampBarPct(b.outcome.cost, costMin, costMax),
      deltaText: `${fmtSignedInt(costDelta.value)} (${fmtSignedPct(costDeltaPct.value)})`,
      historyTone: "tone-emerald",
      tooltip: `留出模拟总成本｜${h.name}：${fmtInt(h.outcome.cost)} 单位 vs ${b.name}：${fmtInt(b.outcome.cost)} 单位`,
    },
  ];
});

const evalResult = computed(() =>
  evaluateThreshold(
    props.payload,
    activeModel.value,
    props.indices,
    currentModel.value.threshold,
    terms.value.pass_bad_cost,
    terms.value.reject_good_cost
  )
);

const matrixStats = computed(() => {
  const e = evalResult.value;
  const totalGood = e.pass_good + e.reject_good;
  const passBadCost = e.pass_bad * terms.value.pass_bad_cost;
  const rejectGoodCost = e.reject_good * terms.value.reject_good_cost;

  const passGoodShare = e.n ? e.pass_good / e.n : null;
  const passBadShare = e.n ? e.pass_bad / e.n : null;
  const rejectGoodShare = e.n ? e.reject_good / e.n : null;
  const rejectBadShare = e.n ? e.reject_bad / e.n : null;

  const passGoodInPass = e.passed ? e.pass_good / e.passed : null;
  const rejectRate = e.n ? e.rejected / e.n : null;
  const goodPassRate = totalGood ? e.pass_good / totalGood : null;
  const badRecall = e.total_bad ? e.reject_bad / e.total_bad : null;
  const reviewPrecision = e.rejected ? e.reject_bad / e.rejected : null;

  const passBadCostShare = e.cost ? passBadCost / e.cost : null;
  const rejectGoodCostShare = e.cost ? rejectGoodCost / e.cost : null;

  let badRateDropText = "无有效分母";
  if (e.bad_rate !== null && e.overall_bad_rate !== null) {
    const diffPp = (e.overall_bad_rate - e.bad_rate) * 100;
    badRateDropText =
      diffPp >= 0
        ? `较基准降 ${diffPp.toFixed(2)}pp`
        : `较基准升 ${Math.abs(diffPp).toFixed(2)}pp`;
  }

  let riskLiftText = "无有效分母";
  if (reviewPrecision !== null && e.bad_rate !== null && e.bad_rate > 0) {
    riskLiftText = `较通过组浓缩 ${(reviewPrecision / e.bad_rate).toFixed(1)}×`;
  } else if (reviewPrecision !== null && e.overall_bad_rate !== null && e.overall_bad_rate > 0) {
    riskLiftText = `较基准浓缩 ${(reviewPrecision / e.overall_bad_rate).toFixed(1)}×`;
  }

  const barPct = (ratio) => (ratio === null ? 0 : Math.max(ratio > 0 ? 6 : 0, Math.min(100, Math.round(ratio * 100))));

  return {
    totalGood,
    passBadCost,
    rejectGoodCost,
    passGoodShare,
    passBadShare,
    rejectGoodShare,
    rejectBadShare,
    passGoodInPass,
    rejectRate,
    goodPassRate,
    badRecall,
    reviewPrecision,
    passBadCostShare,
    rejectGoodCostShare,
    badRateDropText,
    riskLiftText,
    passGoodBar: barPct(passGoodShare),
    passBadBar: barPct(passBadCostShare !== null ? passBadCostShare * 0.6 : passBadShare),
    rejectGoodBar: barPct(rejectGoodShare),
    rejectBadBar: barPct(badRecall),
  };
});

const sliceLabelMap = {
  all: "全部当前观察申请",
  review: "模拟会审名单（全部未通过申请）",
  pass_good: "混淆矩阵：模拟通过 · 实际标签 0",
  pass_bad: "混淆矩阵：模拟通过 · 实际标签 1（漏拦）",
  reject_good: "混淆矩阵：未通过 · 实际标签 0（误拒）",
  reject_bad: "混淆矩阵：未通过 · 实际标签 1（成功拦截）",
};

const sliceLabel = computed(() => sliceLabelMap[activeSlice.value]);

const sliceIndices = computed(() => {
  const idx = props.indices;
  if (activeSlice.value === "all") return Array.from(idx);
  const scores = props.payload.columns.scores[activeModel.value];
  const actual = props.payload.columns.actual;
  const cut = currentModel.value.threshold;
  const out = [];
  for (let k = 0; k < idx.length; k++) {
    const i = idx[k];
    const isPass = scores[i] <= cut;
    const isBad = actual.charCodeAt(i) === 49;
    if (activeSlice.value === "review" && !isPass) out.push(i);
    else if (activeSlice.value === "pass_good" && isPass && !isBad) out.push(i);
    else if (activeSlice.value === "pass_bad" && isPass && isBad) out.push(i);
    else if (activeSlice.value === "reject_good" && !isPass && !isBad) out.push(i);
    else if (activeSlice.value === "reject_bad" && !isPass && isBad) out.push(i);
  }
  return out;
});

const sortedFilteredIndices = computed(() => {
  let list = sliceIndices.value;
  if (searchRef.value) {
    const q = searchRef.value.toUpperCase();
    list = list.filter((i) => `A2-${String(i + 1).padStart(5, "0")}`.includes(q));
  } else {
    list = list.slice();
  }
  const scores = props.payload.columns.scores[activeModel.value];
  if (sortOrder.value === "score_desc") {
    list.sort((a, b) => scores[b] - scores[a]);
  } else if (sortOrder.value === "score_asc") {
    list.sort((a, b) => scores[a] - scores[b]);
  } else {
    list.sort((a, b) => a - b);
  }
  return list;
});

const totalPages = computed(() => Math.max(1, Math.ceil(sortedFilteredIndices.value.length / pageSize)));

const pagedRows = computed(() => {
  const start = (page.value - 1) * pageSize;
  const slice = sortedFilteredIndices.value.slice(start, start + pageSize);
  return slice.map((i) => getRowDetail(props.payload, i, activeModel.value, currentModel.value.threshold));
});

const selectedDetail = computed(() => {
  if (selectedRowIndex.value === null) return null;
  return getRowDetail(
    props.payload,
    selectedRowIndex.value,
    activeModel.value,
    currentModel.value.threshold
  );
});

function selectModel(key) {
  activeModel.value = key;
  page.value = 1;
}

function setSlice(slice) {
  activeSlice.value = slice;
  page.value = 1;
}

function openDetail(rowIndex) {
  selectedRowIndex.value = rowIndex;
}

watch([() => props.indices, searchRef, sortOrder], () => {
  page.value = 1;
});
</script>

<style scoped>
.compare-panel {
  overflow: hidden;
}

.compare-banner {
  padding: 12px 20px;
  background: linear-gradient(90deg, #ecfdf5 0%, #f4fbf8 60%, #f8fafc 100%);
  border-bottom: 1px solid var(--emerald-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.banner-lead {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--ink-primary);
}

.banner-tag {
  font-size: 11px;
  font-weight: 700;
  color: var(--emerald);
  background: #ffffff;
  border: 1px solid var(--emerald-border);
  padding: 2px 8px;
  border-radius: 6px;
}

.banner-pills {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.pill {
  display: inline-flex;
  align-items: center;
  font-size: 12px;
  font-weight: 700;
  padding: 3px 10px;
  border-radius: 999px;
  color: #ffffff;
  white-space: nowrap;
}

.pill-emerald {
  background: var(--emerald);
}

.pill-accent {
  background: var(--accent);
}

.compare-header {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 72px minmax(0, 1fr);
  align-items: stretch;
  border-bottom: 1px solid var(--border);
  background: #ffffff;
}

.side-head {
  appearance: none;
  border: none;
  border-bottom: 3px solid transparent;
  background: transparent;
  padding: 14px 20px;
  cursor: pointer;
  font-family: inherit;
  transition: background-color 0.16s ease, border-color 0.16s ease;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.side-head:hover {
  background: var(--bg-subtle);
}

.side-head.active {
  background: #f0f6ff;
  border-bottom-color: var(--navy);
}

.side-left {
  text-align: right;
  align-items: flex-end;
}

.side-right {
  text-align: left;
  align-items: flex-start;
}

.side-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.vs-divider {
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.06em;
  color: var(--ink-muted);
  border-left: 1px solid #f1f5f9;
  border-right: 1px solid #f1f5f9;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

.butterfly-body {
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.bf-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 124px minmax(0, 1fr);
  align-items: center;
  gap: 12px;
}

.bf-side {
  display: flex;
  align-items: center;
  gap: 12px;
  cursor: pointer;
  transition: opacity 0.18s ease;
}

.bf-side.dimmed {
  opacity: 0.65;
}

.bf-side.dimmed:hover {
  opacity: 0.9;
}

.bf-left {
  justify-content: flex-end;
}

.bf-right {
  justify-content: flex-start;
}

.bf-val {
  font-size: 15px;
  font-weight: 700;
  color: var(--ink-primary);
  min-width: 58px;
}

.bf-left .bf-val {
  text-align: right;
}

.bf-right .bf-val {
  text-align: left;
}

.bf-track {
  flex: 1;
  height: 24px;
  background: var(--bg-muted);
  overflow: hidden;
  display: flex;
}

.bf-track-left {
  border-radius: 6px 0 0 6px;
  justify-content: flex-end;
}

.bf-track-right {
  border-radius: 0 6px 6px 0;
  justify-content: flex-start;
}

.bf-bar {
  height: 100%;
  transition: width 0.25s ease, opacity 0.18s ease;
  display: flex;
  align-items: center;
}

.bf-bar-left {
  border-radius: 6px 0 0 6px;
  justify-content: flex-start;
  padding: 0 10px;
}

.bf-bar-left.tone-emerald {
  background: linear-gradient(90deg, #10b981 0%, #059669 100%);
}

.bf-bar-right {
  border-radius: 0 6px 6px 0;
  background: #64748b;
}

.bf-delta {
  font-size: 12px;
  font-weight: 700;
  color: #ffffff;
  white-space: nowrap;
}

.bf-center {
  text-align: center;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.bf-label {
  font-size: 13px;
  font-weight: 700;
  color: var(--navy);
}

.bf-hint {
  font-size: 11px;
  color: var(--ink-muted);
}

.matrix-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.matrix-grid {
  display: grid;
  grid-template-columns: 164px repeat(2, minmax(0, 1fr)) 176px;
  gap: 10px;
  align-items: stretch;
}

.matrix-corner,
.matrix-col-head,
.matrix-foot-label {
  background: var(--bg-subtle);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 10px 12px;
  font-size: 12px;
  font-weight: 700;
  color: var(--ink-secondary);
  display: flex;
  align-items: center;
  justify-content: center;
  text-align: center;
}

.matrix-row-head {
  background: var(--bg-subtle);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 12px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 4px;
  font-size: 12px;
  color: var(--ink-muted);
}

.matrix-row-head strong {
  font-size: 13px;
  color: var(--navy);
}

.row-head-count {
  font-size: 12px;
  font-weight: 700;
  margin-top: 2px;
}

.text-emerald {
  color: var(--emerald);
}

.text-amber {
  color: var(--amber);
}

.text-accent {
  color: var(--accent);
}

.matrix-cell {
  appearance: none;
  text-align: left;
  border: 2px solid var(--border);
  border-radius: var(--radius-md);
  padding: 14px 16px;
  background: #ffffff;
  cursor: pointer;
  font-family: inherit;
  transition: all 0.15s ease;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 8px;
}

.matrix-cell:hover {
  transform: translateY(-1px);
  box-shadow: var(--shadow-md);
}

.matrix-cell.selected {
  border-color: var(--navy);
  box-shadow: 0 0 0 3px rgba(15, 41, 66, 0.12);
}

.tone-pass-good {
  background: #f5fdf9;
  border-color: #a7f3d0;
}
.tone-pass-bad {
  background: #fff7f8;
  border-color: #fda4af;
}
.tone-reject-good {
  background: #fffbeb;
  border-color: #fcd34d;
}
.tone-reject-bad {
  background: #f3f8ff;
  border-color: #93c5fd;
}

.cell-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.cell-title {
  font-size: 12px;
  font-weight: 700;
  color: var(--ink-secondary);
}

.cell-share {
  font-size: 12px;
  font-weight: 700;
  color: var(--emerald);
}

.cell-pill {
  display: inline-flex;
  align-items: center;
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 6px;
  color: #ffffff;
  white-space: nowrap;
}

.pill-crimson {
  background: var(--crimson);
}

.pill-amber {
  background: var(--amber);
}

.cell-num {
  font-size: 26px;
  font-weight: 800;
  color: var(--ink-primary);
  line-height: 1.1;
}

.cell-bar-track {
  width: 100%;
  height: 7px;
  border-radius: 999px;
  background: rgba(15, 23, 42, 0.08);
  overflow: hidden;
}

.cell-bar {
  height: 100%;
  border-radius: 999px;
  transition: width 0.22s ease;
}

.bar-emerald {
  background: var(--emerald);
}

.bar-crimson {
  background: var(--crimson);
}

.bar-amber {
  background: var(--amber);
}

.bar-accent {
  background: var(--accent);
}

.cell-pct {
  font-size: 12px;
  color: var(--ink-muted);
}

.matrix-margin-card {
  background: var(--bg-subtle);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  gap: 4px;
}

.margin-label {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--ink-muted);
}

.margin-val {
  font-size: 20px;
  font-weight: 800;
  line-height: 1.15;
}

.margin-sub {
  font-size: 11.5px;
  color: var(--ink-secondary);
}

.matrix-foot-cell,
.matrix-foot-cost {
  background: var(--bg-subtle);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 9px 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
}

.matrix-foot-cost {
  justify-content: center;
  gap: 6px;
}

.foot-title {
  color: var(--ink-muted);
  font-weight: 600;
}

.foot-val {
  color: var(--ink-primary);
  font-size: 13px;
  font-weight: 700;
}

.foot-frac {
  font-weight: 500;
  font-size: 11.5px;
  color: var(--ink-muted);
}

.list-tools {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.search-input,
.sort-select {
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm);
  padding: 6px 10px;
  font-size: 12.5px;
  color: var(--ink-primary);
  background: #ffffff;
  font-family: inherit;
}

.search-input {
  width: 210px;
}

.pager {
  margin-top: 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.pager-info {
  font-size: 12px;
  color: var(--ink-muted);
}

.pager-btns {
  display: flex;
  gap: 6px;
}

@media (max-width: 900px) {
  .compare-header {
    grid-template-columns: 1fr;
  }
  .side-left,
  .side-right {
    text-align: left;
    align-items: flex-start;
  }
  .vs-divider {
    display: none;
  }
  .bf-row {
    grid-template-columns: 1fr;
    gap: 6px;
  }
  .bf-center {
    order: -1;
    flex-direction: row;
    justify-content: space-between;
    text-align: left;
  }
  .matrix-grid {
    grid-template-columns: 1fr;
  }
  .matrix-corner,
  .matrix-col-head,
  .matrix-foot-label {
    display: none;
  }
}
</style>
