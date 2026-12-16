<template>
  <Teleport to="body">
    <div v-if="detail" class="drawer-backdrop" @click.self="$emit('close')">
      <aside class="drawer-panel" role="dialog" aria-label="单笔申请核对详情">
        <div class="drawer-header">
          <div>
            <div class="drawer-eyebrow">单笔申请核对 · L3 最少字段展示</div>
            <h3 class="drawer-title mono">{{ detail.ref }}</h3>
          </div>
          <button class="btn btn-sm" type="button" @click="$emit('close')">关闭</button>
        </div>

        <div class="drawer-body">
          <!-- Block 1: Decision -->
          <section class="drawer-section">
            <h4 class="section-heading">1. 模拟审批判定（{{ modelName }}）</h4>
            <div class="decision-banner" :class="detail.passed ? 'pass' : 'reject'">
              <div>
                <div class="decision-status">
                  {{ detail.passed ? "模拟通过" : "未通过（进入模拟会审）" }}
                </div>
                <div class="decision-rule num">
                  风险分数 {{ detail.score.toFixed(6) }}
                  {{ detail.passed ? "≤" : ">" }}
                  当前阈值 {{ detail.threshold.toFixed(6) }}
                </div>
              </div>
              <span class="badge" :class="detail.passed ? 'badge-emerald' : 'badge-amber'">
                {{ detail.passed ? "通过" : "未通过" }}
              </span>
            </div>
          </section>

          <!-- Block 2: Pre-application Facts -->
          <section class="drawer-section">
            <h4 class="section-heading">2. 申请时可知事实（严格区分零与未知）</h4>
            <div class="fact-grid">
              <div class="fact-item">
                <span class="fact-key">可见征信账户数</span>
                <span class="fact-val num">
                  {{ detail.facts.bureau_account_n === null ? "未知" : `${detail.facts.bureau_account_n} 个` }}
                </span>
              </div>
              <div class="fact-item">
                <span class="fact-key">历史拒绝占比</span>
                <span class="fact-val num">
                  {{
                    detail.facts.prev_refused_share === null
                      ? "未知（无有效决定）"
                      : `${(detail.facts.prev_refused_share * 100).toFixed(2)}%`
                  }}
                </span>
              </div>
              <div class="fact-item">
                <span class="fact-key">可识别已到期期数</span>
                <span class="fact-val num">
                  {{ detail.facts.inst_due_n === null ? "未知" : `${detail.facts.inst_due_n} 期` }}
                </span>
              </div>
            </div>

            <div class="group-tags">
              <div v-for="(val, key) in detail.groups" :key="key" class="group-tag">
                <span class="group-tag-k">{{ dimensions[key]?.title || key }}</span>
                <span class="group-tag-v">{{ val }}</span>
              </div>
            </div>
          </section>

          <!-- Block 3: Post-hoc Label -->
          <section class="drawer-section after-box">
            <h4 class="section-heading">3. 事后回看（仅用于离线对账，申请时不可知）</h4>
            <div class="after-row">
              <span>实际还款困难标签</span>
              <span class="badge" :class="detail.actual === 1 ? 'badge-crimson' : 'badge-emerald'">
                标签：{{ detail.actual }}（{{ detail.actual === 1 ? "出现还款困难" : "未标记还款困难" }}）
              </span>
            </div>
            <p class="after-note">
              说明：单笔历史事实与模型分数仅反映排序位置，不构成因果或个体归因，不用于真实授信决策。页面不展示原始申请编号、性别、年龄与收入具体金额。
            </p>
          </section>
        </div>
      </aside>
    </div>
  </Teleport>
</template>

<script setup>
defineProps({
  detail: { type: Object, default: null },
  modelName: { type: String, default: "" },
  dimensions: { type: Object, required: true },
});

defineEmits(["close"]);
</script>

<style scoped>
.drawer-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.36);
  backdrop-filter: blur(2px);
  z-index: 60;
  display: flex;
  justify-content: flex-end;
}

.drawer-panel {
  width: min(460px, 94vw);
  height: 100%;
  background: #ffffff;
  box-shadow: var(--shadow-drawer);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.drawer-header {
  padding: 18px 20px;
  border-bottom: 1px solid var(--border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.drawer-eyebrow {
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.drawer-title {
  margin: 2px 0 0;
  font-size: 18px;
  color: var(--navy);
}

.drawer-body {
  padding: 18px 20px 28px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.drawer-section {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.section-heading {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--navy);
}

.decision-banner {
  padding: 14px 16px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.decision-banner.pass {
  background: var(--emerald-soft);
  border-color: var(--emerald-border);
}

.decision-banner.reject {
  background: var(--amber-soft);
  border-color: var(--amber-border);
}

.decision-status {
  font-size: 15px;
  font-weight: 700;
  color: var(--ink-primary);
}

.decision-rule {
  font-size: 12px;
  color: var(--ink-secondary);
  margin-top: 2px;
}

.fact-grid {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  overflow: hidden;
}

.fact-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  border-bottom: 1px solid #f1f5f9;
  font-size: 13px;
}

.fact-item:last-child {
  border-bottom: none;
}

.fact-key {
  color: var(--ink-muted);
}

.fact-val {
  font-weight: 600;
  color: var(--ink-primary);
}

.group-tags {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.group-tag {
  background: var(--bg-subtle);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.group-tag-k {
  font-size: 11px;
  color: var(--ink-muted);
}

.group-tag-v {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-primary);
}

.after-box {
  background: #fafafa;
  border: 1px dashed var(--border-strong);
  border-radius: var(--radius-md);
  padding: 14px 16px;
}

.after-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 13px;
  font-weight: 600;
}

.after-note {
  margin: 0;
  font-size: 12px;
  color: var(--ink-muted);
  line-height: 1.5;
}
</style>
