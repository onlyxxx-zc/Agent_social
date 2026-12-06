<template>
  <div class="view-shell">
    <AppTopbar title="内容创作" @open-menu="$emit('open-menu')">
      <template #tabs>
        <span v-if="studio.topicDirection && studio.currentStep > 0" class="studio-crumb">
          <span class="status-dot" :class="'plat-' + studio.activeStyle"></span>
          <span>{{ studio.styleLabelText }}</span>
          <span class="crumb-sep" aria-hidden="true">/</span>
          <strong class="truncate">{{ studio.topicDirection }}</strong>
        </span>
      </template>
      <template #actions>
        <button
          v-if="studio.currentStep === 4"
          type="button"
          class="btn btn-secondary btn-sm"
          :disabled="studio.exporting"
          @click="studio.exportPostHtml()"
        >
          <AppIcon name="download" :size="14" />
          {{ studio.exporting ? '导出中…' : '导出 HTML' }}
        </button>
        <button v-if="studio.currentStep > 0" type="button" class="btn btn-ghost btn-sm" @click="studio.reset()">
          重新开始
        </button>
      </template>
    </AppTopbar>

    <StepRail :steps="STEP_ITEMS" :current="studio.currentStep" />

    <div class="view-scroll">
      <div :class="studio.currentStep === 0 ? 'container-narrow' : 'container-studio'" class="stack-lg">
        <div class="page-intro">
          <div>
            <p class="page-eyebrow">STEP {{ String(studio.currentStep + 1).padStart(2, '0') }}</p>
            <h2 class="page-h1">{{ studio.pageMeta.title }}</h2>
            <p class="page-desc">{{ studio.pageMeta.hint }}</p>
          </div>
          <span v-if="studio.workflowStatus && studio.currentStep > 0" class="badge">
            {{ studio.statusLabel(studio.workflowStatus) }}
          </span>
        </div>

        <div v-if="studio.currentStep > 0 && (studio.selectedTopic || studio.productContext.length)" class="meta-bar">
          <div v-if="studio.selectedTopic" class="meta-chip">
            <span>选定标题</span>
            <strong>{{ studio.selectedTopic }}</strong>
          </div>
          <div v-for="(hit, idx) in studio.productContext" :key="hit.title + idx" class="meta-chip">
            <span>已命中资料</span>
            <strong>{{ hit.title }}<template v-if="hit.category"> · {{ hit.category }}</template></strong>
          </div>
        </div>

        <div v-if="studio.workflowWarnings.length" class="warn-banner" role="status">
          <AppIcon name="alert" :size="15" />
          <ul>
            <li v-for="(item, idx) in studio.workflowWarnings" :key="idx">{{ item }}</li>
          </ul>
        </div>

        <!-- ============ STEP 0: platform & product ============ -->
        <section v-if="studio.currentStep === 0" class="panel composer-card animate-in">
          <fieldset class="style-fieldset">
            <legend class="field-label">目标发布平台</legend>
            <div class="style-cards stagger">
              <label
                v-for="option in STYLE_OPTIONS"
                :key="option.id"
                class="style-card"
                :class="{ 'is-selected': studio.contentStyle === option.id }"
              >
                <input v-model="studio.contentStyle" class="sr-only" type="radio" name="content-style" :value="option.id" />
                <span class="style-card-top">
                  <span class="style-card-icon" :class="'is-' + option.id">
                    <AppIcon :name="option.id === 'wechat' ? 'file-text' : option.id === 'douyin' ? 'activity' : 'spark'" :size="16" />
                  </span>
                  <span class="style-card-check" aria-hidden="true">
                    <AppIcon v-if="studio.contentStyle === option.id" name="check" :size="11" :stroke-width="2.6" />
                  </span>
                </span>
                <strong>{{ option.label }}</strong>
                <span class="style-card-desc">{{ option.description }}</span>
              </label>
            </div>
          </fieldset>

          <div class="field composer-field">
            <label class="field-label" for="topic">产品名称</label>
            <div class="suggest-box">
              <AppIcon name="search" :size="15" class="suggest-ico" />
              <input
                id="topic"
                v-model="studio.topicDirection"
                class="input suggest-input"
                placeholder="输入产品名称，或从产品资料库中选择"
                autocomplete="off"
                role="combobox"
                aria-autocomplete="list"
                :aria-expanded="studio.productSuggestions.length > 0"
                aria-controls="product-suggestions"
                @input="studio.onProductTyping()"
                @keydown.esc="studio.productSuggestions = []"
                @keyup.enter="studio.handleStart()"
              />
              <ul v-if="studio.productSuggestions.length" id="product-suggestions" class="suggest-list" role="listbox">
                <li v-for="item in studio.productSuggestions" :key="item.source_id" role="option" :aria-selected="false">
                  <button type="button" @click="studio.pickProduct(item)">
                    <span class="suggest-name">{{ item.product_name }}</span>
                    <span v-if="item.category" class="badge">{{ item.category }}</span>
                  </button>
                </li>
              </ul>
            </div>
            <span class="field-hint">
              资料库里没有的商品也可以直接输入；选择已有产品会自动关联介绍与商品实拍图。
            </span>
          </div>

          <div class="composer-foot">
            <button type="button" class="btn btn-ghost btn-sm" @click="$router.push('/library')">
              <AppIcon name="folder" :size="14" />
              管理产品资料库
            </button>
            <button
              type="button"
              class="btn btn-primary"
              :disabled="!studio.topicDirection.trim() || studio.loading"
              @click="studio.handleStart()"
            >
              <AppIcon name="spark" :size="15" />
              {{ studio.loading ? '正在生成选题…' : '生成候选选题' }}
            </button>
          </div>
        </section>

        <!-- ============ STEP 1: topics ============ -->
        <section v-if="studio.currentStep === 1" class="panel panel-pad stack-md animate-in">
          <div v-if="studio.loading && studio.generatedTopics.length === 0" class="stack-md">
            <div class="loading-row">
              <AppIcon name="refresh" :size="15" class="spin" />
              <span>正在结合产品卖点规划候选标题…</span>
            </div>
            <div v-for="i in 4" :key="i" class="skeleton" style="height: 56px; border-radius: 10px"></div>
          </div>

          <div v-else class="topic-list">
            <p v-if="studio.generatedTopics.length === 0" class="field-hint">暂未获取到候选选题，请尝试重新开始。</p>
            <button
              v-for="(topic, index) in studio.generatedTopics"
              :key="index"
              type="button"
              class="topic-card"
              :class="{ 'is-selected': studio.selectedTopic === topic }"
              :aria-pressed="studio.selectedTopic === topic"
              @click="studio.selectedTopic = topic"
            >
              <span class="topic-no mono">{{ String(index + 1).padStart(2, '0') }}</span>
              <span class="topic-text">{{ topic }}</span>
              <span class="topic-radio" aria-hidden="true"></span>
            </button>
          </div>
          <p v-if="studio.loading && studio.generatedTopics.length" class="field-hint" role="status">
            还在生成其他选题，可以先看已有标题。
          </p>

          <div class="step-actions">
            <button type="button" class="btn btn-secondary" @click="studio.reset()">重新输入产品</button>
            <button
              type="button"
              class="btn btn-primary"
              :disabled="!studio.selectedTopic || studio.loading"
              @click="studio.handleSelectTopic()"
            >
              {{ studio.loading ? '等待选题生成…' : '确认选题并写文案' }}
            </button>
          </div>
        </section>

        <!-- ============ STEP 2: copy review ============ -->
        <section v-if="studio.currentStep === 2" class="review-two-col animate-in">
          <article class="panel panel-pad draft-panel">
            <div v-if="studio.loading && !studio.articleContent" class="stack-md">
              <div class="loading-row">
                <AppIcon name="refresh" :size="15" class="spin" />
                <span>正在按所选标题撰写正文…</span>
              </div>
              <div class="skeleton" style="width: 55%; height: 22px"></div>
              <div class="skeleton" style="width: 100%; height: 14px"></div>
              <div class="skeleton" style="width: 92%; height: 14px"></div>
              <div class="skeleton" style="width: 84%; height: 14px"></div>
            </div>
            <template v-else>
              <div class="draft-head">
                <span class="badge">{{ studio.styleLabelText }}草稿</span>
                <span v-if="studio.loading" class="writing-pill">
                  <span class="status-dot accent"></span>
                  实时写入中…
                </span>
              </div>
              <div class="prose" v-html="studio.articleHtml"></div>
              <span v-if="studio.loading" class="typing-cursor"></span>
            </template>
          </article>

          <aside class="panel panel-pad review-sidebar stack-md">
            <div>
              <h3 class="panel-title">文案审阅与操作</h3>
              <p class="panel-sub">确认无误后进入配图；如需修改可直接填写意见后重写。</p>
            </div>

            <div class="field">
              <label class="field-label" for="feedback">修改意见（驳回时可选填）</label>
              <textarea
                id="feedback"
                v-model="studio.feedback"
                class="textarea"
                style="min-height: 120px"
                placeholder="例如：开头换成一个具体差旅痛点场景，语气更口语化，少用感叹号。"
                :disabled="studio.loading"
              ></textarea>
              <span class="field-hint">留空直接点「驳回重写」，模型会自行重构一版。</span>
            </div>

            <div class="review-sidebar-btns">
              <button type="button" class="btn btn-primary" :disabled="studio.loading" @click="studio.handleApprove()">
                <AppIcon name="check" :size="15" />
                通过并生成配图
              </button>
              <button type="button" class="btn btn-danger" :disabled="studio.loading" @click="studio.handleReject()">
                驳回重写
              </button>
            </div>
          </aside>
        </section>

        <!-- ============ STEP 3: image review ============ -->
        <section v-if="studio.currentStep === 3" class="panel panel-pad stack-md animate-in">
          <div v-if="studio.loading && studio.postImages.length === 0" class="stack-md">
            <div class="loading-row">
              <AppIcon name="refresh" :size="15" class="spin" />
              <span>正在匹配商品实拍图并生成场景配图…</span>
            </div>
            <div class="image-review-grid">
              <div v-for="i in 3" :key="i" class="skeleton" style="aspect-ratio: 3 / 4; border-radius: 10px"></div>
            </div>
          </div>

          <template v-else>
            <div class="img-review-banner">
              <span>整组确认无误后点击「通过并发布」。AI 生成图支持逐张填写意见重画；素材库实拍图保持原貌。</span>
              <span v-if="studio.revisingIndex !== null" class="badge badge-info">正在重画第 {{ studio.revisingIndex + 1 }} 张…</span>
              <span v-else-if="studio.loading" class="badge badge-info">正在发到{{ studio.styleLabelText }}…</span>
            </div>

            <div class="image-review-grid">
              <figure
                v-for="image in studio.visiblePostImages"
                :key="(image.url || image.role) + image.index"
                class="img-card"
                :class="{ 'is-revising': studio.revisingIndex === image.index }"
              >
                <div class="img-frame">
                  <img
                    v-if="image.url"
                    :src="image.url"
                    :alt="image.role === 'cover' ? '封面' : '配图'"
                    loading="lazy"
                    decoding="async"
                  />
                  <div v-else class="img-empty">未匹配到商品实拍图</div>
                  <span v-if="image.role === 'cover'" class="cover-pill">封面</span>
                  <span class="source-pill" :class="studio.imageSourceClass(image)">{{ studio.imageSourceLabel(image) }}</span>
                </div>

                <div v-if="image.source === 'generated'" class="revise-panel">
                  <label class="revise-label" :for="'image-note-' + image.index">这张的修改意见</label>
                  <textarea
                    :id="'image-note-' + image.index"
                    v-model="studio.imageNotes[image.index]"
                    class="textarea revise-textarea"
                    placeholder="例如：人物离行李箱远一点，箱体保持银色"
                    :disabled="studio.revisingIndex === image.index"
                  ></textarea>
                  <button
                    type="button"
                    class="btn btn-secondary btn-sm btn-block"
                    :disabled="studio.revisingIndex !== null || !(studio.imageNotes[image.index] || '').trim()"
                    @click="studio.handleReviseImage(image.index)"
                  >
                    {{ studio.revisingIndex === image.index ? '正在重画…' : '按意见重画' }}
                  </button>
                </div>
              </figure>
            </div>

            <div class="step-actions">
              <span class="field-hint">共 {{ studio.visiblePostImages.length }} 张配图</span>
              <button type="button" class="btn btn-primary" :disabled="studio.loading" @click="studio.handleApproveImages()">
                <AppIcon name="send" :size="14" />
                通过并发布到{{ studio.styleLabelText }}
              </button>
            </div>
          </template>
        </section>

        <!-- ============ STEP 4: final ============ -->
        <section v-if="studio.currentStep === 4" class="final-two-col animate-in">
          <article class="panel panel-pad stack-md">
            <div class="draft-head">
              <span class="badge">{{ studio.previewKicker }}</span>
              <span v-if="studio.publishStatus === 'published'" class="badge badge-ok">{{ studio.publishBadgeLabel }}</span>
            </div>

            <div v-if="studio.visiblePostImages.length > 0" class="final-gallery">
              <figure
                v-for="(image, index) in studio.visiblePostImages"
                :key="(image.url || image.role) + index"
                class="img-card"
              >
                <div class="img-frame">
                  <img
                    v-if="image.url"
                    :src="image.url"
                    :alt="image.role === 'cover' ? '封面' : '配图'"
                    loading="lazy"
                    decoding="async"
                  />
                  <div v-else class="img-empty">未匹配到实拍图</div>
                  <span v-if="image.role === 'cover'" class="cover-pill">封面</span>
                  <span class="source-pill" :class="studio.imageSourceClass(image)">{{ studio.imageSourceLabel(image) }}</span>
                </div>
                <button
                  v-if="image.source === 'missing'"
                  type="button"
                  class="btn btn-ghost btn-sm"
                  @click="studio.hideMissing(image.index)"
                >
                  隐藏占位
                </button>
              </figure>
            </div>
            <div v-else-if="studio.imageUrls.length > 0" class="final-gallery">
              <figure v-for="(url, index) in studio.imageUrls" :key="url + index" class="img-card">
                <div class="img-frame">
                  <img :src="url" :alt="index === 0 ? '封面' : '配图 ' + (index + 1)" loading="lazy" decoding="async" />
                  <span v-if="index === 0" class="cover-pill">封面</span>
                </div>
              </figure>
            </div>

            <h3 class="final-title">{{ studio.postTitle }}</h3>
            <div class="prose" v-html="studio.articleHtml"></div>
          </article>

          <aside class="stack-md">
            <section class="panel panel-pad stack-md">
              <div class="panel-head-inline">
                <h3 class="panel-title">发布状态</h3>
                <span
                  class="badge"
                  :class="{
                    'badge-ok': studio.publishStatus === 'published',
                    'badge-danger': studio.publishStatus === 'failed',
                    'badge-warn': studio.publishStatus === 'unknown' || studio.publishNeedsVerification,
                    'badge-info': !studio.publishNeedsVerification && !['published', 'failed', 'unknown'].includes(studio.publishStatus)
                  }"
                >
                  {{ studio.publishBadgeLabel }}
                </span>
              </div>
              <p class="field-hint" role="status">{{ studio.publishSummary }}</p>
              <p v-if="studio.needsDouyinRetryConfirmation && studio.publishDetail" class="field-hint">
                上次记录：{{ studio.publishDetail }}
              </p>
              <div v-if="studio.publishQr" class="qr-preview">
                <img :src="studio.publishQr" alt="管理员确认扫码" />
                <span class="field-hint">请管理员微信扫码完成发表</span>
              </div>
              <p v-if="studio.publishError" class="inline-err">{{ studio.publishError }}</p>
              <div class="aside-actions">
                <a
                  v-if="studio.publishNeedsVerification"
                  class="btn btn-primary btn-sm"
                  href="/login-browser?mode=publish"
                  target="_blank"
                  rel="noopener"
                >打开抖音验证窗口</a>
                <a
                  v-if="studio.needsDouyinRetryConfirmation"
                  class="btn btn-secondary btn-sm"
                  href="https://creator.douyin.com/creator-micro/content/manage"
                  target="_blank"
                  rel="noopener noreferrer"
                >打开抖音作品管理</a>
                <button
                  v-if="studio.canRepublish && !studio.publishNeedsVerification"
                  type="button"
                  class="btn btn-primary btn-sm"
                  :disabled="studio.loading || studio.publishStatus === 'publishing'"
                  @click="studio.handleRepublish()"
                >
                  <AppIcon name="send" :size="14" />
                  {{ studio.publishStatus === 'publishing' ? '正在发布…' : studio.republishLabel }}
                </button>
                <button type="button" class="btn btn-secondary btn-sm" :disabled="studio.exporting" @click="studio.exportPostHtml()">
                  <AppIcon name="download" :size="14" />
                  {{ studio.exporting ? '正在导出…' : '导出 HTML' }}
                </button>
                <button type="button" class="btn btn-ghost btn-sm" @click="studio.reset()">再做一条</button>
              </div>
            </section>

            <section class="panel panel-pad stack-md">
              <div class="panel-head-inline">
                <h3 class="panel-title">单篇平台数据</h3>
                <button
                  type="button"
                  class="btn btn-ghost btn-sm"
                  :disabled="studio.importingMetrics"
                  @click="studio.importMetrics()"
                >
                  <AppIcon name="refresh" :size="13" :class="{ spin: studio.importingMetrics }" />
                  {{ studio.importingMetrics ? '导入中…' : '导入数据' }}
                </button>
              </div>

              <template v-if="studio.postMetric">
                <div class="mini-metric-grid num">
                  <div><span>阅读</span><strong>{{ studio.postMetric.views }}</strong></div>
                  <div><span>点赞</span><strong>{{ studio.postMetric.likes }}</strong></div>
                  <div><span>收藏</span><strong>{{ studio.postMetric.favorites }}</strong></div>
                  <div><span>评论</span><strong>{{ studio.postMetric.comments }}</strong></div>
                  <div><span>分享</span><strong>{{ studio.postMetric.shares }}</strong></div>
                  <div><span>涨粉</span><strong>{{ studio.postMetric.follows }}</strong></div>
                </div>
                <p class="field-hint num">
                  快照日期：{{ studio.postMetric.snapshot_date }}
                  <span v-if="studio.metricDelta">
                    · 较上次阅读 {{ signedCount(studio.metricDelta.views) }}、点赞 {{ signedCount(studio.metricDelta.likes) }}
                  </span>
                </p>
              </template>
              <p v-else class="field-hint">
                暂无单篇指标。可在「运营数据」自动同步，或将导出的表格放入 data/platform_metrics 后点击导入。
              </p>
            </section>
          </aside>
        </section>

        <!-- ============ telemetry ============ -->
        <section v-if="studio.nodeMetrics.length || studio.threadId" class="panel telemetry-panel animate-in">
          <div class="telemetry-bar">
            <button
              type="button"
              class="telemetry-toggle"
              :aria-expanded="telemetryOpen"
              @click="telemetryOpen = !telemetryOpen"
            >
              <AppIcon name="terminal" :size="15" />
              <span>运行指标与流式日志</span>
              <span v-if="studio.nodeMetrics.length" class="badge num">
                {{ studio.totalDuration }} · {{ studio.totalTokens.toLocaleString() }} tokens
              </span>
              <span v-if="studio.streamLogs.length" class="badge num">{{ studio.streamLogs.length }} 条事件</span>
              <AppIcon name="chevron-down" :size="14" class="fold-chev" :class="{ folded: !telemetryOpen }" />
            </button>
            <div class="telemetry-right">
              <span v-if="studio.threadId" class="mono thread-id-chip">{{ studio.threadId }}</span>
              <button v-if="studio.streamLogs.length" type="button" class="btn btn-ghost btn-sm" @click="studio.clearStreamLogs()">
                清空日志
              </button>
            </div>
          </div>

          <div v-if="telemetryOpen" class="telemetry-body stack-md">
            <p v-if="studio.topicFirstPaintMs !== null || studio.topicsReadyMs !== null" class="field-hint">
              页面实测：
              <span v-if="studio.topicFirstPaintMs !== null">首个选题显示 {{ formatDuration(studio.topicFirstPaintMs) }}</span>
              <span v-if="studio.topicFirstPaintMs !== null && studio.topicsReadyMs !== null"> · </span>
              <span v-if="studio.topicsReadyMs !== null">选题可确认 {{ formatDuration(studio.topicsReadyMs) }}</span>
            </p>
            <div v-if="studio.nodeMetrics.length" class="metrics-table-wrap">
              <table class="data-table">
                <thead>
                  <tr>
                    <th>执行节点</th>
                    <th class="th-num">节点耗时</th>
                    <th class="th-num">输入 Token</th>
                    <th class="th-num">输出 Token</th>
                    <th class="th-num">合计</th>
                    <th>模型</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(item, idx) in studio.nodeMetrics" :key="idx">
                    <td><strong>{{ studio.nodeName(item.node_name) }}</strong></td>
                    <td class="td-num">{{ formatDuration(item.duration_ms) }}</td>
                    <td class="td-num">{{ item.input_tokens || 0 }}</td>
                    <td class="td-num">{{ item.output_tokens || 0 }}</td>
                    <td class="td-num"><strong>{{ item.total_tokens || 0 }}</strong></td>
                    <td class="mono text-xs text-3">{{ item.model || '—' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div>
              <div class="log-head-row">
                <button type="button" class="btn btn-ghost btn-sm" @click="streamLogOpen = !streamLogOpen">
                  {{ streamLogOpen ? '收起流式日志' : '展开流式日志' }} ({{ studio.streamLogs.length }})
                </button>
                <span v-if="studio.streamLogs.length" class="field-hint num">
                  Token 事件 {{ studio.tokenCount }} · 节点更新 {{ studio.updateCount }}
                </span>
              </div>

              <div v-if="streamLogOpen" ref="streamLogList" class="stream-terminal">
                <div v-if="studio.streamLogs.length === 0" class="term-empty">开始生成后，这里会记录实时流式事件。</div>
                <div v-for="log in studio.streamLogs" :key="log.id" class="term-row" :class="'term-' + log.type">
                  <span class="term-time mono">{{ log.time }}</span>
                  <span class="term-type mono">{{ log.type }}</span>
                  <span class="term-msg">{{ log.message }}</span>
                </div>
              </div>
            </div>

            <details v-if="studio.interruptInfo" class="mini-fold">
              <summary>查看中断快照数据</summary>
              <pre class="term-pre mono">{{ JSON.stringify(studio.interruptInfo, null, 2) }}</pre>
            </details>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<script setup>
import { nextTick, ref, watch } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import AppTopbar from '@/components/AppTopbar.vue'
import StepRail from '@/components/StepRail.vue'
import { studio } from '@/stores/studio'
import { STEP_ITEMS, STYLE_OPTIONS } from '@/utils/constants'
import { formatDuration } from '@/utils/format'

defineOptions({ name: 'StudioView' })
defineEmits(['open-menu'])

const telemetryOpen = ref(false)
const streamLogOpen = ref(false)
const streamLogList = ref(null)

function signedCount(value) {
  const num = Number(value) || 0
  return num > 0 ? `+${num}` : String(num)
}

watch(
  () => studio.streamLogs.length,
  async () => {
    if (!streamLogOpen.value) return
    await nextTick()
    if (streamLogList.value) streamLogList.value.scrollTop = streamLogList.value.scrollHeight
  }
)
</script>

<style scoped>
.studio-crumb {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  font-size: var(--text-xs);
  color: var(--ink-3);
}

.studio-crumb strong {
  color: var(--ink);
  font-weight: 600;
}

.crumb-sep {
  color: var(--ink-4);
}

.meta-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.meta-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border-radius: var(--r-sm);
  background: var(--bg-surface);
  border: 1px solid var(--border);
  font-size: var(--text-xs);
  max-width: 100%;
}

.meta-chip span {
  color: var(--ink-3);
  flex: none;
}

.meta-chip strong {
  color: var(--ink);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.warn-banner {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 14px;
  border-radius: var(--r-md);
  background: var(--warn-soft);
  border: 1px solid var(--warn-border);
  color: var(--warn);
  font-size: var(--text-sm);
}

.warn-banner ul {
  padding-left: 16px;
}

/* Step 0 */
.composer-card {
  position: relative;
  padding: 28px;
  display: flex;
  flex-direction: column;
  gap: 26px;
  overflow: hidden;
}

.composer-card::before {
  content: "";
  position: absolute;
  inset: 0 0 auto 0;
  height: 3px;
  background: var(--accent);
  pointer-events: none;
}

.style-fieldset {
  margin: 0;
  padding: 0;
  border: 0;
}

.style-fieldset legend {
  margin-bottom: 10px;
}

.style-cards {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

.style-card {
  position: relative;
  padding: 16px;
  border-radius: var(--r-lg);
  border: 1.5px solid var(--border);
  background: var(--bg-surface);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 6px;
  transition:
    border-color var(--dur) var(--ease),
    background var(--dur) var(--ease),
    box-shadow var(--dur) var(--ease);
}

.style-card:hover {
  border-color: var(--border-strong);
  background: var(--bg-subtle);
  box-shadow: var(--shadow-sm);
}

.style-card.is-selected {
  border-color: var(--accent);
  background: var(--accent-soft);
  box-shadow: inset 0 0 0 1px rgba(201, 71, 61, 0.12), var(--shadow-sm);
}

.style-card:focus-within {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.style-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 2px;
}

.style-card-icon {
  width: 30px;
  height: 30px;
  border-radius: var(--r-sm);
  display: grid;
  place-items: center;
  background: var(--bg-inset);
  color: var(--ink-2);
}

.style-card-icon.is-xiaohongshu {
  background: rgba(240, 53, 74, 0.1);
  color: var(--plat-xhs);
}

.style-card-icon.is-douyin {
  background: rgba(26, 29, 36, 0.08);
  color: var(--plat-douyin);
}

.style-card-icon.is-wechat {
  background: rgba(13, 163, 91, 0.1);
  color: var(--plat-wechat);
}

.style-card-check {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  border: 1.5px solid var(--border-strong);
  display: grid;
  place-items: center;
  color: #fff;
}

.style-card.is-selected .style-card-check {
  background: var(--accent);
  border-color: var(--accent);
}

.style-card strong {
  font-size: var(--text-base);
  font-weight: 650;
}

.style-card-desc {
  font-size: var(--text-xs);
  color: var(--ink-3);
  line-height: 1.5;
}

.composer-field {
  gap: 8px;
}

.suggest-box {
  position: relative;
}

.suggest-ico {
  position: absolute;
  left: 12px;
  top: 12px;
  color: var(--ink-4);
  pointer-events: none;
}

.suggest-input {
  padding-left: 34px;
  height: 42px;
  font-size: var(--text-md);
}

.suggest-list {
  position: absolute;
  z-index: var(--z-popover, 60);
  top: calc(100% + 6px);
  left: 0;
  right: 0;
  margin: 0;
  padding: 6px;
  list-style: none;
  background: var(--bg-surface);
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-lg);
  max-height: 260px;
  overflow-y: auto;
}

.suggest-list button {
  width: 100%;
  padding: 9px 10px;
  border: 0;
  border-radius: var(--r-sm);
  background: transparent;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: var(--text-sm);
  text-align: left;
}

.suggest-list button:hover {
  background: var(--bg-subtle);
}

.suggest-name {
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.composer-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-top: 16px;
  border-top: 1px solid var(--border-subtle);
}

/* Step 1 */
.loading-row {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--ink-2);
}

.topic-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.topic-card {
  width: 100%;
  display: grid;
  grid-template-columns: 30px minmax(0, 1fr) 18px;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  border: 1.5px solid var(--border);
  border-radius: var(--r-lg);
  background: var(--bg-surface);
  text-align: left;
  transition:
    border-color var(--dur) var(--ease),
    background var(--dur) var(--ease),
    transform 240ms var(--ease);
}

.topic-card:hover {
  border-color: var(--border-strong);
  background: var(--bg-subtle);
}

.topic-card.is-selected {
  border-color: var(--accent);
  background: var(--accent-soft);
}

.topic-no {
  font-size: var(--text-xs);
  font-weight: 700;
  color: var(--ink-4);
}

.topic-card.is-selected .topic-no {
  color: var(--accent-strong);
}

.topic-text {
  font-size: var(--text-md);
  font-weight: 550;
  line-height: 1.5;
}

.topic-radio {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  border: 1.5px solid var(--border-strong);
  background: #fff;
}

.topic-card.is-selected .topic-radio {
  border-color: var(--accent);
  background: var(--accent);
  box-shadow: inset 0 0 0 3px #fff;
}

.step-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 14px;
  border-top: 1px solid var(--border-subtle);
}

/* Step 2 */
.review-two-col,
.final-two-col {
  display: grid;
  grid-template-columns: minmax(0, 7fr) minmax(300px, 4.4fr);
  gap: 20px;
  align-items: start;
}

.draft-panel {
  min-height: 320px;
}

.draft-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}

.writing-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-2xs);
  font-weight: 650;
  color: var(--accent-strong);
}

.typing-cursor {
  display: inline-block;
  width: 6px;
  height: 15px;
  vertical-align: -2px;
  margin-left: 2px;
  background: var(--accent);
  animation: blink 1s steps(1) infinite;
}

@keyframes blink {
  0%,
  50% {
    opacity: 1;
  }
  51%,
  100% {
    opacity: 0;
  }
}

.review-sidebar {
  position: sticky;
  top: 0;
}

.review-sidebar-btns {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

/* Step 3 & 4 images */
.img-review-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 10px 14px;
  border-radius: var(--r-md);
  background: var(--bg-subtle);
  border: 1px solid var(--border-subtle);
  font-size: var(--text-xs);
  color: var(--ink-2);
}

.image-review-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
  gap: 16px;
}

.final-gallery {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 12px;
}

.img-card {
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.img-card.is-revising .img-frame img {
  opacity: 0.45;
}

.img-frame {
  position: relative;
  border-radius: var(--r-md);
  border: 1px solid var(--border);
  background: var(--bg-inset);
  overflow: hidden;
  aspect-ratio: 3 / 4;
}

.img-frame img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.img-empty {
  width: 100%;
  height: 100%;
  display: grid;
  place-items: center;
  padding: 14px;
  text-align: center;
  font-size: var(--text-xs);
  color: var(--ink-3);
}

.cover-pill {
  position: absolute;
  top: 8px;
  left: 8px;
  padding: 2px 8px;
  border-radius: var(--r-xs);
  background: var(--accent);
  color: #fff;
  font-size: var(--text-2xs);
  font-weight: 600;
}

.source-pill {
  position: absolute;
  bottom: 8px;
  left: 8px;
  padding: 2px 7px;
  border-radius: var(--r-xs);
  background: rgba(17, 24, 39, 0.72);
  color: #fff;
  font-size: var(--text-2xs);
  font-weight: 500;
}

.source-pill.is-missing {
  background: var(--danger);
}

.revise-panel {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.revise-label {
  font-size: var(--text-2xs);
  font-weight: 600;
  color: var(--ink-2);
}

.revise-textarea {
  min-height: 66px;
  font-size: var(--text-xs);
  padding: 8px 10px;
}

.final-title {
  font-size: var(--text-xl);
  font-weight: 700;
  line-height: 1.35;
  letter-spacing: -0.02em;
}

.qr-preview {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 12px;
  border: 1px dashed var(--border-strong);
  border-radius: var(--r-md);
}

.qr-preview img {
  width: 164px;
  height: 164px;
  object-fit: contain;
}

.inline-err {
  font-size: var(--text-xs);
  color: var(--danger);
}

.aside-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.mini-metric-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
}

.mini-metric-grid > div {
  padding: 10px;
  border-radius: var(--r-md);
  background: var(--bg-subtle);
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.mini-metric-grid span {
  font-size: var(--text-2xs);
  color: var(--ink-3);
}

.mini-metric-grid strong {
  font-size: var(--text-lg);
  font-weight: 700;
}

/* Telemetry */
.telemetry-panel {
  overflow: hidden;
}

.telemetry-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 16px;
}

.telemetry-toggle {
  border: 0;
  padding: 4px 0;
  background: transparent;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--ink-2);
}

.telemetry-toggle:hover {
  color: var(--ink);
}

.fold-chev {
  transition: transform var(--dur) var(--ease);
}

.fold-chev.folded {
  transform: rotate(-90deg);
}

.telemetry-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.thread-id-chip {
  font-size: var(--text-2xs);
  color: var(--ink-4);
  max-width: 220px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.telemetry-body {
  padding: 16px;
  border-top: 1px solid var(--border-subtle);
}

.metrics-table-wrap {
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  overflow: hidden;
}

.log-head-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.stream-terminal {
  margin-top: 8px;
  max-height: 280px;
  overflow: auto;
  padding: 10px 12px;
  border-radius: var(--r-md);
  background: #0f172a;
  color: #e2e8f0;
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.55;
}

.term-empty {
  color: #94a3b8;
  text-align: center;
  padding: 16px 0;
}

.term-row {
  display: grid;
  grid-template-columns: 74px 92px minmax(0, 1fr);
  gap: 8px;
  padding: 3px 0;
  border-bottom: 1px solid rgba(148, 163, 184, 0.1);
}

.term-row:last-child {
  border-bottom: 0;
}

.term-time {
  color: #64748b;
}

.term-type {
  color: #38bdf8;
  font-weight: 600;
}

.term-error .term-type,
.term-error .term-msg {
  color: #fca5a5;
}

.term-done .term-type {
  color: #86efac;
}

.term-msg {
  overflow-wrap: anywhere;
}

.mini-fold summary {
  cursor: pointer;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ink-3);
}

.term-pre {
  margin: 8px 0 0;
  padding: 12px;
  border-radius: var(--r-md);
  background: #0f172a;
  color: #cbd5e1;
  font-size: 12px;
  overflow: auto;
  max-height: 240px;
}

@media (max-width: 960px) {
  .review-two-col,
  .final-two-col {
    grid-template-columns: 1fr;
  }

  .review-sidebar {
    position: static;
  }
}

@media (max-width: 640px) {
  .style-cards {
    grid-template-columns: 1fr;
  }

  .thread-id-chip {
    display: none;
  }

  .term-row {
    grid-template-columns: 64px 78px minmax(0, 1fr);
  }
}
</style>
