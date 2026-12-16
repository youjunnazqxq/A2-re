const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { test } = require("node:test");

const { chromium } = require(process.env.A2_NODE_MODULES
  ? path.join(process.env.A2_NODE_MODULES, "playwright")
  : "playwright");

const root = path.resolve(__dirname, "..");
const json = (relative) => JSON.parse(fs.readFileSync(path.join(root, relative), "utf8"));
const fmt = new Intl.NumberFormat("zh-CN");
const pct = (x) => (100 * x).toFixed(2) + "%";

test("Vue offline dashboard reconciles with report across all 3 pages", async () => {
  const report = json("delivery/results.json");
  const groups = json("analysis/groups.json");
  const releaseFile = path.join(root, "private/dashboard.html");
  const source = fs.readFileSync(releaseFile, "utf8");

  const payload = JSON.parse(
    source.split('<script id="payload" type="application/json">')[1].split("</script>")[0]
  );
  assert.equal(payload.release, report.release);
  assert.equal(groups.release, report.release);
  assert.doesNotMatch(source, /SK_ID_CURR/);

  const n = report.split.holdout.n;
  const winner = report.winner;
  const winning = report.models[winner];
  const expected = winning.holdout_policy;

  const browser = await chromium.launch({
    channel: process.env.A2_BROWSER_CHANNEL || (process.platform === "win32" ? "msedge" : undefined),
  });

  try {
    const context = await browser.newContext({ offline: true, viewport: { width: 1536, height: 1020 } });
    const page = await context.newPage();
    const requests = [];
    const errors = [];
    page.on("request", (req) => requests.push(req.url()));
    page.on("pageerror", (err) => errors.push(err.message));

    await page.goto(pathToFileURL(releaseFile).href, { waitUntil: "load" });
    await page.waitForSelector(".topbar");

    // 1. Page 1: Policy Simulation
    const metaText = await page.locator(".meta-pill").textContent();
    assert.ok(metaText.includes(fmt.format(n)));
    const officialRow = page.locator("tr.row-official");
    const officialText = await officialRow.textContent();
    for (const token of [
      fmt.format(expected.passed),
      pct(expected.rate),
      fmt.format(expected.pass_bad),
      pct(expected.bad_rate),
      fmt.format(expected.cost),
    ]) {
      assert.ok(officialText.includes(token), `Official row missing ${token}`);
    }

    const md = fs.readFileSync(path.join(root, "delivery/report.md"), "utf8");
    assert.ok(
      md.includes(
        `| ${fmt.format(expected.passed)} | ${pct(expected.rate)} | ${fmt.format(expected.pass_bad)} | ${pct(expected.bad_rate)} | ${fmt.format(expected.cost)} |`
      )
    );

    if (process.env.A2_SCREENSHOTS) {
      await page.waitForTimeout(350);
      await page.screenshot({ path: path.join(root, "private/policy.png"), fullPage: true });
    }

    // Cost weight only change: 10 -> 17
    await page.locator("#cost-weight").fill("17");
    const cost17 = expected.pass_bad * 17 + expected.reject_good;
    const trialRowText = await page.locator("tr.row-trial-active").textContent();
    assert.ok(trialRowText.includes(fmt.format(expected.passed)));
    assert.ok(trialRowText.includes(fmt.format(cost17)));
    assert.ok((await officialRow.textContent()).includes(fmt.format(expected.cost)));

    // Preset reject all -> zero denominator protection
    await page.getByRole("button", { name: "全拒", exact: true }).click();
    const kpiTextsReject = await page.locator(".kpi-card").allTextContents();
    assert.ok(kpiTextsReject.some((t) => t.includes("无有效分母")));

    // Preset pass all
    await page.getByRole("button", { name: "全过", exact: true }).click();
    const kpiTextsPassAll = await page.locator(".kpi-card").allTextContents();
    assert.ok(kpiTextsPassAll.some((t) => t.includes(fmt.format(n))));

    // Reset to official
    await page.getByRole("button", { name: "恢复推荐", exact: true }).click();
    const kpiTextsRestored = await page.locator(".kpi-card").allTextContents();
    assert.ok(kpiTextsRestored.some((t) => t.includes(fmt.format(expected.cost))));

    // 2. Page 2: Risk Distribution & Segmentation Drilldown
    await page.getByRole("button", { name: /风险分布与分层下钻/ }).click();
    await page.waitForSelector(".seg-table-box");
    if (process.env.A2_SCREENSHOTS) {
      await page.waitForTimeout(350);
      await page.screenshot({ path: path.join(root, "private/risk.png"), fullPage: true });
    }

    // Drill into income <= 10w
    const incomeGroup = groups.holdout.income.find((r) => r.group === "≤10万");
    await page.locator(".seg-table-box tbody tr", { hasText: "≤10万" }).click();
    assert.ok((await page.locator(".meta-pill").textContent()).includes(fmt.format(incomeGroup.n)));
    const riskCards = await page.locator(".kpi-card").allTextContents();
    assert.ok(riskCards.some((t) => t.includes(pct(incomeGroup.rate))));
    assert.ok(riskCards.some((t) => t.includes(`${pct(incomeGroup.lo)}–${pct(incomeGroup.hi)}`)));

    // Cross-page propagation check
    await page.getByRole("button", { name: /审批通过率模拟/ }).click();
    assert.ok((await page.locator(".meta-pill").textContent()).includes(fmt.format(incomeGroup.n)));

    // Clear filter
    await page.getByRole("button", { name: "清除全部筛选" }).click();
    assert.ok((await page.locator(".meta-pill").textContent()).includes(fmt.format(n)));

    // Drill into bureau = no visible bureau
    await page.getByRole("button", { name: /风险分布与分层下钻/ }).click();
    await page.getByRole("button", { name: "历史征信账户", exact: true }).click();
    const bureauGroup = groups.holdout.bureau.find((r) => r.group === "无可见征信账户");
    await page.locator(".seg-table-box tbody tr", { hasText: "无可见征信账户" }).click();
    assert.ok((await page.locator(".meta-pill").textContent()).includes(fmt.format(bureauGroup.n)));
    await page.getByRole("button", { name: "清除全部筛选" }).click();

    // 3. Page 3: Model Comparison & Confusion Matrix Drilldown
    await page.getByRole("button", { name: /模型对照与会审下钻/ }).click();
    await page.waitForSelector(".matrix-grid");

    const observedMatrices = {};
    for (const [key, modelMeta] of Object.entries(report.models)) {
      const cardTitle = key === "history" ? "工程特征版" : "申请主表基线";
      await page.locator(".model-card", { hasText: cardTitle }).click();
      const cardText = await page.locator(".model-card", { hasText: cardTitle }).textContent();
      assert.ok(cardText.includes(modelMeta.holdout.auc.toFixed(6)));
      assert.ok(cardText.includes(modelMeta.holdout.ks.toFixed(6)));

      const cellMap = [
        ["pass_good", ".tone-pass-good .cell-num"],
        ["pass_bad", ".tone-pass-bad .cell-num"],
        ["reject_good", ".tone-reject-good .cell-num"],
        ["reject_bad", ".tone-reject-bad .cell-num"],
      ];
      const obs = {};
      let sum = 0;
      for (const [cellKey, sel] of cellMap) {
        const val = Number((await page.locator(sel).textContent()).replaceAll(",", ""));
        assert.equal(val, modelMeta.holdout_policy[cellKey]);
        obs[cellKey] = val;
        sum += val;
      }
      assert.equal(sum, n);
      observedMatrices[key] = obs;
    }

    // Switch back to recommended model and drill into reject_good -> single detail drawer
    await page.locator(".model-card", { hasText: "工程特征版" }).click();
    await page.locator(".tone-reject-good").click();
    assert.ok((await page.locator(".card-title", { hasText: "误拒" }).textContent()).includes(fmt.format(expected.reject_good)));

    if (process.env.A2_SCREENSHOTS) {
      await page.waitForTimeout(300);
      await page.screenshot({ path: path.join(root, "private/review.png"), fullPage: true });
    }

    await page.locator("table.data-table tbody tr").first().click();
    await page.waitForSelector(".drawer-panel");
    const drawerText = await page.locator(".drawer-panel").textContent();
    assert.match(drawerText, /模拟审批判定.*申请时可知事实.*事后回看/s);
    assert.ok(drawerText.includes("标签：0"));
    assert.doesNotMatch(drawerText, /SK_ID_CURR/);

    await page.locator(".drawer-panel").getByRole("button", { name: "关闭" }).click();

    // Assert zero remote requests and zero JS errors
    assert.deepEqual(errors, []);
    assert.deepEqual(
      requests.filter((url) => !url.startsWith("file:") && !url.startsWith("data:")),
      []
    );

    const receipt = {
      release: report.release,
      framework: "Vue 3 + Vite + ECharts (singlefile)",
      browser: browser.version(),
      html_bytes: fs.statSync(releaseFile).size,
      holdout_n: n,
      winner,
      recommended: expected,
      costs: { default: expected.cost, weight_17: cost17 },
      matrices: observedMatrices,
      filters: { income: incomeGroup, bureau: bureauGroup },
      zero_approval: true,
      restored: true,
      remote_requests: 0,
      page_errors: 0,
    };
    fs.writeFileSync(path.join(root, "private/browser-audit.json"), JSON.stringify(receipt, null, 2) + "\n");
  } finally {
    await browser.close();
  }
});
