<template>
  <div class="stack-16">
    <!-- Page Header -->
    <div class="page-header">
      <h2 class="page-title">模型对照与会审下钻</h2>
      <span class="badge" :class="winnerModel.auc >= 0.78 ? 'badge-emerald' : 'badge-amber'">
        课程 AUC 基准 0.78：{{ winnerModel.name }}{{ winnerModel.auc >= 0.78 ? "已达标" : "未达标" }}（{{ winnerModel.auc.toFixed(4) }}）
      </span>
    </div>

    <!-- Model Comparison Cards (Clickable Switcher) -->
    <div class="grid-2">
      <div
        v-for="key in modelKeys"
        :key="key"
        class="card model-card"
        :class="{ active: activeModel === key }"
        @click="selectModel(key)"
      >
        <div class="model-card-top">
          <div>
            <h3 class="card-title">{{ payload.models[key].name }}</h3>
            <p class="card-subtitle">
              特征 {{ payload.models[key].features }} 列 · {{ payload.models[key].trees }} 棵树 · 拟合 {{ payload.models[key].fit_seconds.toFixed(2) }} 秒
            </p>
          </div>
          <span class="badge" :class="key === payload.winner ? 'badge-emerald' : 'badge-muted'">
            {{ key === payload.winner ? "报告推荐" : "基线对照" }}
          </span>
        </div>

        <div class="model-metrics num">
          <div class="mm-item">
            <span class="mm-label">最终留出 AUC</span>
            <strong class="mm-val" :class="{ 'text-emerald': payload.models[key].auc >= 0.78 }">
              {{ payload.models[key].auc.toFixed(6) }}
            </strong>
          </div>
          <div class="mm-item">
            <span class="mm-label">最终留出 KS</span>
            <strong class="mm-val">{{ payload.models[key].ks.toFixed(6) }}</strong>
          </div>
          <div class="mm-item">
            <span class="mm-label">锁定业务阈值</span>
            <strong class="mm-val mono">{{ payload.models[key].threshold.toFixed(6) }}</strong>
          </div>
          <div class="mm-item">
            <span class="mm-label">留出模拟总成本</span>
            <strong class="mm-val">{{ fmtInt(payload.models[key].outcome.cost) }}</strong>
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

      <div class="matrix-grid">
        <div class="matrix-corner">模拟审批结果 \ 实际标签</div>
        <div class="matrix-col-head">实际标签 0（未标记困难）</div>
        <div class="matrix-col-head">实际标签 1（出现还款困难）</div>

        <div class="matrix-row-head">
          <strong>模拟通过</strong>
          <span>分数 ≤ {{ currentModel.threshold.toFixed(4) }}</span>
        </div>
        <button
          type="button"
          class="matrix-cell tone-pass-good"
          :class="{ selected: activeSlice === 'pass_good' }"
          @click="setSlice('pass_good')"
        >
          <div class="cell-title">通过 · 标签 0（正常通过）</div>
          <div class="cell-num num">{{ fmtInt(evalResult.pass_good) }}</div>
          <div class="cell-pct num">占当前群体 {{ fmtPct(evalResult.n ? evalResult.pass_good / evalResult.n : null) }}</div>
        </button>
        <button
          type="button"
          class="matrix-cell tone-pass-bad"
          :class="{ selected: activeSlice === 'pass_bad' }"
          @click="setSlice('pass_bad')"
        >
          <div class="cell-title">通过 · 标签 1（漏拦坏账）</div>
          <div class="cell-num num">{{ fmtInt(evalResult.pass_bad) }}</div>
          <div class="cell-pct num">单位权重 × {{ terms.pass_bad_cost }} · 占比 {{ fmtPct(evalResult.n ? evalResult.pass_bad / evalResult.n : null) }}</div>
        </button>

        <div class="matrix-row-head">
          <strong>未通过（会审）</strong>
          <span>分数 &gt; {{ currentModel.threshold.toFixed(4) }}</span>
        </div>
        <button
          type="button"
          class="matrix-cell tone-reject-good"
          :class="{ selected: activeSlice === 'reject_good' }"
          @click="setSlice('reject_good')"
        >
          <div class="cell-title">未通过 · 标签 0（误拒正常）</div>
          <div class="cell-num num">{{ fmtInt(evalResult.reject_good) }}</div>
          <div class="cell-pct num">单位权重 × {{ terms.reject_good_cost }} · 占比 {{ fmtPct(evalResult.n ? evalResult.reject_good / evalResult.n : null) }}</div>
        </button>
        <button
          type="button"
          class="matrix-cell tone-reject-bad"
          :class="{ selected: activeSlice === 'reject_bad' }"
          @click="setSlice('reject_bad')"
        >
          <div class="cell-title">未通过 · 标签 1（成功拦截）</div>
          <div class="cell-num num">{{ fmtInt(evalResult.reject_bad) }}</div>
          <div class="cell-pct num">占当前群体 {{ fmtPct(evalResult.n ? evalResult.reject_bad / evalResult.n : null) }}</div>
        </button>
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
import { evaluateThreshold, fmtInt, fmtPct, getRowDetail } from "../utils/metrics.js";

const props = defineProps({
  payload: { type: Object, required: true },
  indices: { type: Object, required: true },
});

const modelKeys = ["history", "baseline"];
const activeModel = ref(props.payload.winner);
const activeSlice = ref("review"); // default to simulated review list for immediate business relevance
const searchRef = ref("");
const sortOrder = ref("score_desc");
const page = ref(1);
const pageSize = 15;
const selectedRowIndex = ref(null);

const currentModel = computed(() => props.payload.models[activeModel.value]);
const winnerModel = computed(() => props.payload.models[props.payload.winner]);
const terms = computed(() => props.payload.terms);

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
.model-card {
  padding: 18px 20px;
  cursor: pointer;
  border: 2px solid var(--border);
  transition: all 0.16s ease;
}

.model-card:hover {
  border-color: #93c5fd;
}

.model-card.active {
  border-color: var(--navy);
  background: linear-gradient(180deg, #ffffff 0%, #f8fbff 100%);
  box-shadow: var(--shadow-md);
}

.model-card-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}

.model-metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.mm-item {
  background: var(--bg-subtle);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.mm-label {
  font-size: 11px;
  color: var(--ink-muted);
}

.mm-val {
  font-size: 15px;
  color: var(--ink-primary);
}

.text-emerald {
  color: var(--emerald);
}

.matrix-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.matrix-grid {
  display: grid;
  grid-template-columns: 180px repeat(2, minmax(0, 1fr));
  gap: 10px;
  align-items: stretch;
}

.matrix-corner,
.matrix-col-head {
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

.matrix-cell {
  appearance: none;
  text-align: left;
  border: 2px solid var(--border);
  border-radius: var(--radius-md);
  padding: 16px 18px;
  background: #ffffff;
  cursor: pointer;
  font-family: inherit;
  transition: all 0.15s ease;
  display: flex;
  flex-direction: column;
  gap: 4px;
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
  background: #f8fffe;
  border-color: #d1fae5;
}
.tone-pass-bad {
  background: #fffafb;
  border-color: #fecdd3;
}
.tone-reject-good {
  background: #fffdf5;
  border-color: #fde68a;
}
.tone-reject-bad {
  background: #f8fbff;
  border-color: #bfdbfe;
}

.cell-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-secondary);
}

.cell-num {
  font-size: 26px;
  font-weight: 700;
  color: var(--ink-primary);
  line-height: 1.2;
}

.cell-pct {
  font-size: 12px;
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
  .model-metrics {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .matrix-grid {
    grid-template-columns: 1fr;
  }
  .matrix-corner,
  .matrix-col-head {
    display: none;
  }
}
</style>
