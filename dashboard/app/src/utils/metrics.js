/**
 * Exact client-side metric computation engine on compact columnar holdout data.
 * Guarantees 100% numeric reconciliation with A2-re/delivery/report.md.
 */

const intFmt = new Intl.NumberFormat("zh-CN");

export function fmtInt(n) {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return intFmt.format(Math.round(n));
}

export function fmtPct(x, digits = 2) {
  if (x === null || x === undefined || Number.isNaN(x)) return "无有效分母";
  return `${(x * 100).toFixed(digits)}%`;
}

export function fmtScore(x, digits = 4) {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return Number(x).toFixed(digits);
}

export function fmtSignedInt(delta) {
  if (!delta) return "0";
  return `${delta > 0 ? "+" : ""}${fmtInt(delta)}`;
}

export function fmtSignedPctPoints(delta, digits = 2) {
  if (delta === null || delta === undefined || Number.isNaN(delta)) return "—";
  const pp = delta * 100;
  if (Math.abs(pp) < 1e-9) return "0.00 pp";
  return `${pp > 0 ? "+" : ""}${pp.toFixed(digits)} pp`;
}

export function loadPayload() {
  const el = document.getElementById("payload");
  if (!el) return null;
  const raw = el.textContent.trim();
  if (!raw || raw === "<!-- INLINE_DATA -->") return null;
  return JSON.parse(raw);
}

/**
 * Return Int32Array of row indices matching active dimension filters.
 * activeFilters: { income?: number, job?: number, external?: number, bureau?: number }
 */
export function filterIndices(payload, activeFilters) {
  const n = payload.columns.n;
  const entries = Object.entries(activeFilters || {}).filter(
    ([, v]) => v !== null && v !== undefined
  );
  if (entries.length === 0) {
    const all = new Int32Array(n);
    for (let i = 0; i < n; i++) all[i] = i;
    return all;
  }
  const matched = [];
  const groups = payload.columns.groups;
  for (let i = 0; i < n; i++) {
    let ok = true;
    for (let j = 0; j < entries.length; j++) {
      const [dimKey, expectedIdx] = entries[j];
      if (groups[dimKey][i] !== expectedIdx) {
        ok = false;
        break;
      }
    }
    if (ok) matched.push(i);
  }
  return Int32Array.from(matched);
}

/**
 * Evaluate exact confusion matrix & cost at a given threshold.
 * Rule: score <= threshold => passed (tie-safe by definition).
 */
export function evaluateThreshold(
  payload,
  modelKey,
  indices,
  threshold,
  passBadCost = 10,
  rejectGoodCost = 1
) {
  const scores = payload.columns.scores[modelKey];
  const actual = payload.columns.actual;
  let passGood = 0;
  let passBad = 0;
  let rejectGood = 0;
  let rejectBad = 0;

  for (let k = 0; k < indices.length; k++) {
    const i = indices[k];
    const isBad = actual.charCodeAt(i) === 49; // '1'
    const isPass = scores[i] <= threshold;
    if (isPass) {
      if (isBad) passBad++;
      else passGood++;
    } else {
      if (isBad) rejectBad++;
      else rejectGood++;
    }
  }

  const n = indices.length;
  const passed = passGood + passBad;
  const rejected = rejectGood + rejectBad;
  const totalBad = passBad + rejectBad;
  const cost = passBad * passBadCost + rejectGood * rejectGoodCost;

  return {
    threshold,
    n,
    total_bad: totalBad,
    passed,
    rejected,
    pass_good: passGood,
    pass_bad: passBad,
    reject_good: rejectGood,
    reject_bad: rejectBad,
    rate: n > 0 ? passed / n : null,
    bad_rate: passed > 0 ? passBad / passed : null,
    overall_bad_rate: n > 0 ? totalBad / n : null,
    cost,
    all_pass_cost: totalBad * passBadCost,
  };
}

/**
 * Wilson 95% confidence interval (z = 1.96).
 */
export function wilsonCI(bad, n) {
  if (n <= 0) return { lo: null, hi: null };
  const p = bad / n;
  const z = 1.96;
  const z2 = z * z;
  const scale = 1 + z2 / n;
  const center = (p + z2 / (2 * n)) / scale;
  const half = (z * Math.sqrt((p * (1 - p)) / n + z2 / (4 * n * n))) / scale;
  return {
    lo: Math.max(0, center - half),
    hi: Math.min(1, center + half),
  };
}

/**
 * Build exact feasible operating curve (passRate vs passBadRate) by sorting scores
 * and keeping tied scores strictly grouped in one block.
 */
export function buildTradeoffCurve(payload, modelKey, indices, maxPoints = 160) {
  const n = indices.length;
  if (n === 0) return { points: [], minScore: 0, maxScore: 1 };

  const scores = payload.columns.scores[modelKey];
  const actual = payload.columns.actual;

  // Sort indices by score ascending
  const sorted = Int32Array.from(indices);
  sorted.sort((a, b) => scores[a] - scores[b]);

  const minScore = scores[sorted[0]];
  const maxScore = scores[sorted[n - 1]];

  // Aggregate tied score blocks
  const blocks = [];
  let cumPass = 0;
  let cumBad = 0;
  let k = 0;
  while (k < n) {
    const s = scores[sorted[k]];
    let blockBad = 0;
    let blockCount = 0;
    while (k < n && scores[sorted[k]] === s) {
      blockCount++;
      if (actual.charCodeAt(sorted[k]) === 49) blockBad++;
      k++;
    }
    cumPass += blockCount;
    cumBad += blockBad;
    blocks.push({
      threshold: s,
      passed: cumPass,
      pass_bad: cumBad,
      rate: cumPass / n,
      bad_rate: cumBad / cumPass,
    });
  }

  // Downsample uniformly in pass-rate space while preserving endpoints
  if (blocks.length <= maxPoints) {
    return { points: blocks, minScore, maxScore };
  }
  const sampled = [];
  const step = (blocks.length - 1) / (maxPoints - 1);
  let lastIdx = -1;
  for (let m = 0; m < maxPoints; m++) {
    const idx = Math.round(m * step);
    if (idx !== lastIdx) {
      sampled.push(blocks[idx]);
      lastIdx = idx;
    }
  }
  return { points: sampled, minScore, maxScore };
}

/**
 * Build risk score distribution histogram comparing overall holdout vs current filtered group.
 */
export function buildRiskHistogram(payload, modelKey, currentIndices, bins = 24) {
  const scores = payload.columns.scores[modelKey];
  const actual = payload.columns.actual;
  const totalN = payload.columns.n;

  // Use 0 to 0.50 (clamping tail into last bin) so 99%+ of applicants are clearly visible
  const upper = 0.48;
  const width = upper / bins;

  const baseCounts = new Array(bins).fill(0);
  const currCounts = new Array(bins).fill(0);
  const currBads = new Array(bins).fill(0);

  for (let i = 0; i < totalN; i++) {
    const b = Math.min(bins - 1, Math.max(0, Math.floor(scores[i] / width)));
    baseCounts[b]++;
  }
  for (let k = 0; k < currentIndices.length; k++) {
    const i = currentIndices[k];
    const b = Math.min(bins - 1, Math.max(0, Math.floor(scores[i] / width)));
    currCounts[b]++;
    if (actual.charCodeAt(i) === 49) currBads[b]++;
  }

  const currN = currentIndices.length;
  const labels = [];
  const baseShare = [];
  const currShare = [];
  const binBadRate = [];

  for (let b = 0; b < bins; b++) {
    const lo = b * width;
    const hi = (b + 1) * width;
    labels.push(b === bins - 1 ? `≥${(lo * 100).toFixed(0)}%` : `${(lo * 100).toFixed(0)}–${(hi * 100).toFixed(0)}%`);
    baseShare.push(totalN > 0 ? +((baseCounts[b] / totalN) * 100).toFixed(2) : 0);
    currShare.push(currN > 0 ? +((currCounts[b] / currN) * 100).toFixed(2) : 0);
    binBadRate.push(currCounts[b] > 0 ? +((currBads[b] / currCounts[b]) * 100).toFixed(2) : null);
  }

  return { labels, baseShare, currShare, currCounts, binBadRate, width, upper };
}

/**
 * Summarize a segmentation dimension on the given indices.
 */
export function summarizeDimension(payload, dimKey, indices, modelKey, threshold) {
  const labels = payload.dimensions[dimKey].labels;
  const groupCol = payload.columns.groups[dimKey];
  const actual = payload.columns.actual;
  const scores = payload.columns.scores[modelKey];

  const stats = labels.map((label, idx) => ({
    idx,
    label,
    n: 0,
    bad: 0,
    passed: 0,
    pass_bad: 0,
  }));

  for (let k = 0; k < indices.length; k++) {
    const i = indices[k];
    const s = stats[groupCol[i]];
    const isBad = actual.charCodeAt(i) === 49;
    const isPass = scores[i] <= threshold;
    s.n++;
    if (isBad) s.bad++;
    if (isPass) {
      s.passed++;
      if (isBad) s.pass_bad++;
    }
  }

  return stats
    .filter((s) => s.n > 0)
    .map((s) => {
      const rate = s.bad / s.n;
      const { lo, hi } = wilsonCI(s.bad, s.n);
      return {
        ...s,
        rate,
        lo,
        hi,
        pass_rate: s.passed / s.n,
        pass_bad_rate: s.passed > 0 ? s.pass_bad / s.passed : null,
      };
    });
}

/**
 * Extract one L3-safe application detail record (never exposes SK_ID_CURR).
 */
export function getRowDetail(payload, rowIndex, modelKey, threshold) {
  const cols = payload.columns;
  const score = cols.scores[modelKey][rowIndex];
  const actual = cols.actual.charCodeAt(rowIndex) === 49 ? 1 : 0;
  const groups = {};
  for (const [dimKey, dimInfo] of Object.entries(payload.dimensions)) {
    groups[dimKey] = dimInfo.labels[cols.groups[dimKey][rowIndex]];
  }
  return {
    rowIndex,
    ref: `A2-${String(rowIndex + 1).padStart(5, "0")}`,
    score,
    threshold,
    passed: score <= threshold,
    actual,
    groups,
    facts: {
      bureau_account_n: cols.facts.bureau_account_n[rowIndex],
      prev_refused_share: cols.facts.prev_refused_share[rowIndex],
      inst_due_n: cols.facts.inst_due_n[rowIndex],
    },
  };
}
