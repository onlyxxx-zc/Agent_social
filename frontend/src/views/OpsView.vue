<template>
  <div class="view-shell">
    <AppTopbar title="运营数据" @open-menu="$emit('open-menu')">
      <template #tabs>
        <div class="topbar-tabs" role="tablist" aria-label="运营数据视图">
          <button
            v-for="(tab, index) in OPS_TABS"
            :key="tab.id"
            :ref="(el) => setTabRef(el, index)"
            type="button"
            role="tab"
            class="topbar-tab"
            :class="{ 'is-active': ops.activeTab.value === tab.id }"
            :aria-selected="ops.activeTab.value === tab.id"
            :tabindex="ops.activeTab.value === tab.id ? 0 : -1"
            @click="ops.activeTab.value = tab.id"
            @keydown="onTabKey($event, index)"
          >
            {{ tab.label }}
            <span v-if="tab.id === 'contents' && ops.contentsMeta.value.total" class="tab-pill num">
              {{ ops.contentsMeta.value.total }}
            </span>
          </button>
        </div>
      </template>

      <template #actions>
        <button
          type="button"
          class="demo-chip"
          :class="{ 'is-on': ops.demoMode.value }"
          :aria-pressed="ops.demoMode.value"
          title="示例内容与指标仅供预览；账号连接状态和同步时间保持真实"
          @click="ops.toggleDemo()"
        >
          <span class="status-dot" :class="ops.demoMode.value ? 'accent' : ''"></span>
          示例数据
        </button>
        <button type="button" class="conn-chip" title="查看平台连接状态" @click="ops.activeTab.value = 'accounts'">
          <span class="status-dot" :class="ops.connectedCount.value ? 'ok' : 'warn'"></span>
          <span class="num">{{ ops.connectedCount.value }}/{{ PLATFORMS.length }} 已连接</span>
        </button>
        <button
          type="button"
          class="btn btn-secondary btn-sm"
          :disabled="ops.syncing.value || ops.demoMode.value"
          @click="ops.handleRefresh()"
        >
          <AppIcon name="refresh" :size="14" :class="{ spin: ops.syncing.value }" />
          <span>{{ ops.syncing.value ? '同步中…' : '立即同步' }}</span>
        </button>
      </template>
    </AppTopbar>

    <div class="view-scroll">
      <div class="container-wide stack-lg">
        <div v-if="ops.displayError.value" class="ops-alert" role="alert">
          <div class="ops-alert-copy">
            <AppIcon name="alert" :size="16" />
            <span>{{ ops.displayError.value }}</span>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" @click="ops.loadAll()">重试</button>
        </div>

        <div v-if="ops.initialLoading.value" class="stack-lg">
          <div class="kpi-strip">
            <div v-for="i in 4" :key="i" class="kpi-cell">
              <div class="skeleton" style="width: 72px; height: 14px"></div>
              <div class="skeleton" style="width: 96px; height: 28px; margin-top: 10px"></div>
              <div class="skeleton" style="width: 120px; height: 12px; margin-top: 8px"></div>
            </div>
          </div>
          <div class="panel panel-pad">
            <div class="skeleton" style="width: 180px; height: 18px"></div>
            <div class="skeleton" style="width: 100%; height: 220px; margin-top: 16px"></div>
          </div>
        </div>

        <template v-else-if="ops.activeTab.value === 'overview'">
          <section class="ops-hero animate-in">
            <span class="hero-orb hero-orb-a" aria-hidden="true"></span>
            <span class="hero-orb hero-orb-b" aria-hidden="true"></span>
            <div class="hero-main">
              <p class="hero-eyebrow">
                <span class="hero-pulse"></span>
                运营总览 · 近 30 天
              </p>
              <h2 class="hero-title">把数据，变成下一步动作。</h2>
              <p class="hero-sub">
                {{ ops.activePlatformCount.value }} 个平台有内容 · {{ ops.inWindowContents.value.length }} 条内容 · {{ lastSyncLabel }}
              </p>
              <div class="hero-actions">
                <button
                  type="button"
                  class="btn btn-primary"
                  :disabled="ops.syncing.value || ops.demoMode.value"
                  @click="ops.handleRefresh()"
                >
                  <AppIcon name="refresh" :size="15" :class="{ spin: ops.syncing.value }" />
                  {{ ops.syncing.value ? '正在同步…' : '立即同步数据' }}
                </button>
                <button type="button" class="btn btn-secondary" @click="ops.activeTab.value = 'review'">
                  查看周期复盘
                  <AppIcon name="arrow-right" :size="14" />
                </button>
              </div>
            </div>
            <div class="hero-stats num">
              <div class="hero-stat">
                <span>综合互动率</span>
                <strong>{{ formatRate(interactionRate) }}</strong>
              </div>
              <div class="hero-stat">
                <span>平均 RQIC</span>
                <strong>{{ ops.avgScore.value ?? '—' }}</strong>
              </div>
              <div class="hero-stat">
                <span>单条最高分</span>
                <strong>{{ topScore ?? '—' }}</strong>
              </div>
            </div>
          </section>

          <section class="kpi-grid stagger" aria-label="核心指标">
            <article class="kpi-card">
              <div class="kpi-card-top">
                <span class="kpi-icon is-red"><AppIcon name="file-text" :size="15" /></span>
                <span class="badge">{{ ops.activePlatformCount.value }} 个平台</span>
              </div>
              <div class="kpi-label">近 30 天内容</div>
              <div class="kpi-value">
                <AnimatedNumber :value="ops.inWindowContents.value.length" />
                <span class="kpi-unit">条</span>
              </div>
              <div class="kpi-card-bottom">
                <span class="kpi-meta">全部历史 {{ ops.scoredContents.value.length }} 条</span>
              </div>
            </article>

            <article class="kpi-card is-blue">
              <div class="kpi-card-top">
                <span class="kpi-icon is-blue"><AppIcon name="activity" :size="15" /></span>
                <span class="kpi-trend" :class="trendDelta.cls">{{ trendDelta.text }}</span>
              </div>
              <div class="kpi-label">近 30 天阅读 / 播放</div>
              <div class="kpi-value">
                <AnimatedNumber :value="ops.windowTotals.value.views" :format="formatNumber" />
              </div>
              <div class="kpi-card-bottom">
                <span class="kpi-meta">
                  条均 {{ ops.inWindowContents.value.length ? formatNumber(Math.round(ops.windowTotals.value.views / ops.inWindowContents.value.length)) : '—' }}
                </span>
                <Sparkline :values="ops.sparkViews.value" color="var(--chart-2)" />
              </div>
            </article>

            <article class="kpi-card is-green">
              <div class="kpi-card-top">
                <span class="kpi-icon is-green"><AppIcon name="users" :size="15" /></span>
                <span class="badge">{{ formatRate(interactionRate) }} 互动率</span>
              </div>
              <div class="kpi-label">近 30 天互动总量</div>
              <div class="kpi-value">
                <AnimatedNumber :value="ops.windowTotals.value.interactions" :format="formatNumber" />
              </div>
              <div class="kpi-card-bottom">
                <span class="kpi-meta">赞 {{ ops.windowTotals.value.likes }} · 藏 {{ ops.windowTotals.value.collects }} · 评 {{ ops.windowTotals.value.comments }}</span>
                <Sparkline :values="ops.sparkInteractions.value" color="var(--chart-3)" />
              </div>
            </article>

            <article class="kpi-card is-amber">
              <div class="kpi-card-top">
                <span class="kpi-icon is-amber"><AppIcon name="target" :size="15" /></span>
                <span v-if="ops.avgScore.value !== null" class="badge" :class="scoreBadge(ops.avgScore.value)">{{ scoreTier(ops.avgScore.value) }}</span>
              </div>
              <div class="kpi-label">平均 RQIC 评分</div>
              <div class="kpi-value">
                <AnimatedNumber :value="ops.avgScore.value ?? 0" />
                <span class="kpi-unit">/ 100</span>
              </div>
              <div class="kpi-card-bottom">
                <span class="kpi-meta">触达 25% · 质量 30% · 互动 30% · 转化 15%</span>
                <Sparkline :values="ops.sparkScore.value" color="var(--chart-4)" />
              </div>
            </article>
          </section>

          <div v-if="!ops.scoredContents.value.length" class="panel empty-panel">
            <div class="empty-block">
              <div class="empty-icon"><AppIcon name="chart" :size="20" /></div>
              <div class="empty-title">还没有可分析的内容数据</div>
              <p class="empty-desc">连接小红书、抖音或公众号后同步一次，图表会自动生成；也可以先打开右上角「示例数据」预览可视化效果。</p>
              <div class="empty-actions">
                <button type="button" class="btn btn-primary btn-sm" @click="$emit('go-create')">新建笔记</button>
                <button type="button" class="btn btn-secondary btn-sm" @click="ops.activeTab.value = 'accounts'">连接平台账号</button>
                <button type="button" class="btn btn-ghost btn-sm" @click="ops.toggleDemo()">预览示例数据</button>
              </div>
            </div>
          </div>

          <div v-else class="ops-grid">
            <section class="panel chart-panel span-8">
              <div class="panel-head">
                <div class="panel-head-main">
                  <span class="panel-icon is-red"><AppIcon name="activity" :size="15" /></span>
                  <div>
                    <h2 class="panel-title">流量与互动趋势</h2>
                    <p class="panel-sub">近 30 天按发布日聚合，悬停或用方向键查看单日明细</p>
                  </div>
                </div>
                <span class="badge num">峰值 {{ formatNumber(Math.max(...ops.trendSeries.value[0].values)) }}</span>
              </div>
              <div class="panel-body">
                <TrendChart
                  :labels="ops.trendLabels.value"
                  :series="ops.trendSeries.value"
                  :height="218"
                  :total-label="`30 天合计 ${formatNumber(ops.windowTotals.value.views)}`"
                />
              </div>
            </section>

            <section class="panel chart-panel span-4">
              <div class="panel-head">
                <div class="panel-head-main">
                  <span class="panel-icon is-blue"><AppIcon name="pie" :size="15" /></span>
                  <div>
                    <h2 class="panel-title">平台流量构成</h2>
                    <p class="panel-sub">近 30 天各平台阅读 / 播放占比</p>
                  </div>
                </div>
              </div>
              <div class="panel-body donut-body">
                <DonutChart
                  :segments="ops.platformShare.value"
                  :size="156"
                  :thickness="15"
                  center-label="总阅读 / 播放"
                  :center-value="formatNumber(ops.windowTotals.value.views)"
                />
                <ul class="share-list">
                  <li v-for="item in ops.platformShare.value" :key="item.id">
                    <span class="legend-dot" :style="{ background: item.color }"></span>
                    <span class="share-name">{{ item.label }}</span>
                    <span class="share-value num">{{ formatNumber(item.value) }}</span>
                    <span class="share-pct num">{{ sharePct(item.value, ops.windowTotals.value.views) }}%</span>
                  </li>
                </ul>
              </div>
            </section>

            <section class="panel chart-panel span-4">
              <div class="panel-head">
                <div class="panel-head-main">
                  <span class="panel-icon is-amber"><AppIcon name="target" :size="15" /></span>
                  <div>
                    <h2 class="panel-title">RQIC 能力雷达</h2>
                    <p class="panel-sub">近 30 天评分内容的四维均值</p>
                  </div>
                </div>
                <span class="badge badge-accent num">{{ ops.rqicAverage.value?.total ?? '—' }} 分</span>
              </div>
              <div class="panel-body radar-body">
                <RadarChart :axes="ops.rqicAxes.value" :size="260" />
                <ul class="dim-list">
                  <li v-for="dim in dimensionRows" :key="dim.code">
                    <span class="dim-code mono">{{ dim.code }}</span>
                    <span class="dim-label">{{ dim.label }}</span>
                    <span class="dim-weight">{{ dim.weight }}</span>
                    <strong class="num">{{ dim.value ?? '—' }}</strong>
                  </li>
                </ul>
              </div>
            </section>

            <section class="panel chart-panel span-4">
              <div class="panel-head">
                <div class="panel-head-main">
                  <span class="panel-icon is-violet"><AppIcon name="chart" :size="15" /></span>
                  <div>
                    <h2 class="panel-title">内容阅读 Top 6</h2>
                    <p class="panel-sub">点击条目查看完整诊断</p>
                  </div>
                </div>
              </div>
              <div class="panel-body">
                <BarList
                  :items="ops.topByViews.value"
                  interactive
                  empty-text="暂无可排序内容"
                  @select="ops.selectedItem.value = $event.raw"
                />
              </div>
            </section>

            <section class="panel chart-panel span-4">
              <div class="panel-head">
                <div class="panel-head-main">
                  <span class="panel-icon is-green"><AppIcon name="users" :size="15" /></span>
                  <div>
                    <h2 class="panel-title">互动结构</h2>
                    <p class="panel-sub">点赞 / 收藏 / 评论 / 分享占比</p>
                  </div>
                </div>
              </div>
              <div class="panel-body stack-md">
                <div class="stack-bar" role="img" :aria-label="interactionAria">
                  <span
                    v-for="item in ops.interactionBreakdown.value"
                    :key="item.key"
                    class="stack-seg"
                    :style="{ width: stackWidth(item.value), background: item.color }"
                    :title="`${item.label} ${item.value}`"
                  ></span>
                </div>
                <ul class="interaction-list">
                  <li v-for="item in ops.interactionBreakdown.value" :key="item.key">
                    <span class="legend-dot" :style="{ background: item.color }"></span>
                    <span class="share-name">{{ item.label }}</span>
                    <strong class="num">{{ formatNumber(item.value) }}</strong>
                    <span class="share-pct num">{{ sharePct(item.value, ops.windowTotals.value.interactions) }}%</span>
                  </li>
                </ul>
                <p class="panel-footnote">互动率 {{ formatRate(interactionRate) }} · 加权后计入 I 维度</p>
              </div>
            </section>

          </div>

          <button
            type="button"
            class="more-toggle"
            :aria-expanded="showMore"
            @click="showMore = !showMore"
          >
            <span class="more-toggle-icon">
              <AppIcon :name="showMore ? 'arrow-up' : 'arrow-down'" :size="16" />
            </span>
            <span class="more-toggle-copy">
              <strong>{{ showMore ? '收起详细分析' : '展开详细分析' }}</strong>
              <span>发布节奏 · 评分分布 · 平台状态 · 最新发布</span>
            </span>
            <span class="more-toggle-count num">4 项</span>
          </button>

          <Transition name="more">
            <div v-show="showMore" class="more-section">
              <div class="ops-grid">
                <section class="panel chart-panel span-6">
                  <div class="panel-head">
                    <div class="panel-head-main">
                      <span class="panel-icon is-red"><AppIcon name="calendar" :size="15" /></span>
                      <div>
                        <h2 class="panel-title">发布节奏</h2>
                        <p class="panel-sub">近 30 天各星期发布内容的阅读 / 播放</p>
                      </div>
                    </div>
                  </div>
                  <div class="panel-body">
                    <ColumnChart
                      :labels="ops.weekdaySeries.value.labels"
                      :series="[{ label: '阅读 / 播放', color: 'var(--chart-1)', values: ops.weekdaySeries.value.views }]"
                      :height="164"
                    />
                  </div>
                </section>

                <section class="panel chart-panel span-6">
                  <div class="panel-head">
                    <div class="panel-head-main">
                      <span class="panel-icon is-blue"><AppIcon name="layers" :size="15" /></span>
                      <div>
                        <h2 class="panel-title">评分分布</h2>
                        <p class="panel-sub">近 30 天内容 RQIC 总分区间</p>
                      </div>
                    </div>
                  </div>
                  <div class="panel-body">
                    <ColumnChart
                      :labels="ops.scoreBuckets.value.map((item) => item.label)"
                      :series="[{ label: '内容条数', color: 'var(--chart-5)', values: ops.scoreBuckets.value.map((item) => item.count) }]"
                      :height="164"
                      :formatter="(value) => `${value} 条`"
                    />
                  </div>
                </section>
              </div>

              <div class="overview-split">
            <section class="panel">
              <div class="panel-head">
                <div class="panel-head-main">
                  <span class="panel-icon is-green"><AppIcon name="link" :size="15" /></span>
                  <div>
                    <h2 class="panel-title">接入平台状态</h2>
                    <p class="panel-sub">实时同步各创作者后台数据，未连接平台可随时扫码接入</p>
                  </div>
                </div>
                <button type="button" class="btn btn-ghost btn-sm" @click="ops.activeTab.value = 'accounts'">
                  管理账号
                  <AppIcon name="chevron-right" :size="14" />
                </button>
              </div>
              <ul class="plat-list">
                <li v-for="platform in ops.platformSummaries.value" :key="platform.id" class="plat-row">
                  <div class="plat-row-main">
                    <span class="status-dot" :class="'plat-' + platform.id"></span>
                    <div class="plat-row-title">
                      <strong>{{ platform.name }}</strong>
                      <span class="badge" :class="platform.connected ? 'badge-ok' : ''">{{ platform.connected ? '已连接' : statusLabel(platform.state) }}</span>
                    </div>
                  </div>
                  <div class="plat-row-stats num">
                    <div class="plat-stat"><span class="plat-stat-k">粉丝</span><strong>{{ platform.connected ? formatNumber(platform.fans) : '—' }}</strong></div>
                    <div class="plat-stat"><span class="plat-stat-k">近 30 天</span><strong>{{ platform.connected ? platform.count + ' 条' : '—' }}</strong></div>
                    <div class="plat-stat"><span class="plat-stat-k">{{ platform.viewLabel }}</span><strong>{{ platform.connected ? formatNumber(platform.views) : '—' }}</strong></div>
                  </div>
                  <div class="plat-row-act">
                    <button v-if="platform.connected" type="button" class="btn btn-ghost btn-sm" @click="ops.jumpToPlatformContents(platform.id)">看内容</button>
                    <button v-else type="button" class="btn btn-secondary btn-sm" @click="ops.activeTab.value = 'accounts'">去连接</button>
                  </div>
                </li>
              </ul>
            </section>

            <section class="panel spotlight-card">
              <div class="panel-head">
                <div class="panel-head-main">
                  <span class="panel-icon is-red"><AppIcon name="spark" :size="15" /></span>
                  <div>
                    <h2 class="panel-title">最新发布聚焦</h2>
                    <p class="panel-sub">追踪最近一条内容的反馈与得分</p>
                  </div>
                </div>
                <button v-if="ops.latestContent.value" type="button" class="btn btn-ghost btn-sm" @click="ops.openCoverPicker(ops.latestContent.value)">
                  <AppIcon name="image" :size="14" />
                  换封面
                </button>
              </div>

              <div v-if="!ops.latestContent.value" class="empty-block">
                <div class="empty-icon"><AppIcon name="spark" :size="20" /></div>
                <div class="empty-title">暂无最新发布记录</div>
                <p class="empty-desc">发布后系统会自动匹配产品封面并回收阅读与互动表现。</p>
                <button type="button" class="btn btn-primary btn-sm" @click="$emit('go-create')">去创作笔记</button>
              </div>

              <div v-else class="spotlight-body">
                <div class="spotlight-top">
                  <button type="button" class="spotlight-cover" title="点击更换封面" @click="ops.openCoverPicker(ops.latestContent.value)">
                    <img v-if="ops.latestContent.value.cover" :src="ops.latestContent.value.cover" :alt="ops.latestContent.value.title" loading="lazy" />
                    <span v-else class="spotlight-cover-empty">
                      <AppIcon name="image" :size="22" />
                      <span>点击选封面</span>
                    </span>
                  </button>
                  <div class="spotlight-info">
                    <div class="spotlight-badges">
                      <span class="plat-pill">
                        <span class="status-dot" :class="'plat-' + ops.latestContent.value.platform"></span>
                        {{ ops.platformName(ops.latestContent.value.platform) }}
                      </span>
                      <span class="badge num">{{ formatShortDate(ops.latestContent.value.date) }}</span>
                    </div>
                    <h3 class="spotlight-title">{{ ops.latestContent.value.title }}</h3>
                    <p v-if="ops.latestContent.value.coverProductName" class="spotlight-product">
                      关联商品：{{ ops.latestContent.value.coverProductName }}
                    </p>
                    <div class="spotlight-score-row">
                      <span class="spotlight-score-num num">{{ ops.latestContent.value.total ?? '—' }}</span>
                      <span class="spotlight-score-meta">
                        <template v-if="ops.latestContent.value.total !== null">RQIC 综合分 / 100</template>
                        <template v-else>未进入近 30 天评分</template>
                      </span>
                    </div>
                  </div>
                </div>

                <div class="spotlight-metrics num">
                  <div class="sm-item">
                    <span>{{ ops.latestContent.value.platform === 'douyin' ? '播放' : '阅读' }}</span>
                    <strong>{{ formatNumber(ops.latestContent.value.views) }}</strong>
                  </div>
                  <div class="sm-item">
                    <span>赞 + 藏</span>
                    <strong>{{ formatNumber(ops.latestContent.value.likes + ops.latestContent.value.collects) }}</strong>
                  </div>
                  <div class="sm-item">
                    <span>互动率</span>
                    <strong>{{ formatRate(ops.latestContent.value.engRate) }}</strong>
                  </div>
                </div>

                <div class="rqic-detail-list">
                  <div v-for="dim in rqicDimensions(ops.latestContent.value)" :key="dim.key" class="rqic-detail-row">
                    <div class="rqic-detail-head">
                      <span><strong>{{ dim.code }}</strong> {{ dim.label }}</span>
                      <span class="mono">{{ dim.value !== null ? dim.value : '—' }}</span>
                    </div>
                    <div class="bar-track">
                      <div class="bar-fill" :style="{ width: (dim.value ?? 0) + '%', background: dim.color }"></div>
                    </div>
                  </div>
                </div>

                <div class="insight-box">
                  <div class="insight-box-title">数据观察</div>
                  <p>{{ buildAdvice(ops.latestContent.value) }}</p>
                </div>

                <div class="spotlight-actions">
                  <button type="button" class="btn btn-secondary btn-sm" @click="ops.selectedItem.value = ops.latestContent.value">查看完整指标</button>
                  <button type="button" class="btn btn-primary btn-sm" @click="$emit('go-create')">
                    <AppIcon name="plus" :size="14" />
                    再写一条
                  </button>
                </div>
              </div>
            </section>
          </div>
            </div>
          </Transition>
        </template>

        <!-- ==================== Contents ==================== -->
        <template v-else-if="ops.activeTab.value === 'contents'">
          <section class="kpi-strip" aria-label="内容筛选汇总">
            <div class="kpi-cell">
              <div class="kpi-label"><span>当前筛选内容</span></div>
              <div class="kpi-value">{{ ops.filteredContents.value.length }}<span class="kpi-unit">条</span></div>
              <div class="kpi-meta">{{ ops.windowLabel.value }} · 来自 {{ ops.filteredPlatformCount.value }} 个平台</div>
            </div>
            <div class="kpi-cell">
              <div class="kpi-label"><span>总阅读 / 播放</span></div>
              <div class="kpi-value">{{ formatNumber(ops.filteredTotals.value.views) }}</div>
              <div class="kpi-meta">赞 {{ ops.filteredTotals.value.likes }} · 藏 {{ ops.filteredTotals.value.collects }} · 评 {{ ops.filteredTotals.value.comments }}</div>
            </div>
            <div class="kpi-cell">
              <div class="kpi-label"><span>平均互动率</span></div>
              <div class="kpi-value">{{ formatRate(ops.filteredTotals.value.avgEngRate) }}</div>
              <div class="kpi-meta">（赞 + 藏 + 评 + 转）/ 阅读播放</div>
            </div>
            <div class="kpi-cell">
              <div class="kpi-label"><span>近 30 天平均总分</span></div>
              <div class="kpi-value">
                {{ ops.filteredTotals.value.avgScore ?? '—' }}<span v-if="ops.filteredTotals.value.avgScore !== null" class="kpi-unit">/ 100</span>
              </div>
              <div class="kpi-meta">{{ ops.filteredTotals.value.scoredCount }} 条参与 RQIC 评分</div>
            </div>
          </section>

          <section v-if="ops.scatterPoints.value.length" class="panel chart-panel">
            <div class="panel-head">
              <div class="panel-head-main">
                <span class="panel-icon is-violet"><AppIcon name="activity" :size="15" /></span>
                <div>
                  <h2 class="panel-title">阅读 × 互动率分布</h2>
                  <p class="panel-sub">气泡越大互动量越高；点击气泡查看该条内容诊断</p>
                </div>
              </div>
            </div>
            <div class="panel-body">
              <ScatterChart
                :points="ops.scatterPoints.value"
                :height="250"
                x-label="阅读 / 播放"
                y-label="互动率"
                @select="ops.selectedItem.value = $event.raw"
              />
            </div>
          </section>

          <section class="panel">
            <div class="panel-head">
              <div class="panel-head-main">
                <span class="panel-icon is-violet"><AppIcon name="file-text" :size="15" /></span>
                <div>
                  <h2 class="panel-title">内容明细</h2>
                  <p class="panel-sub">按 RQIC 总分、阅读 / 播放与互动率筛选排序</p>
                </div>
              </div>
              <span class="badge num">{{ ops.filteredContents.value.length }} 条</span>
            </div>
            <div class="table-toolbar">
              <div class="segmented" role="tablist" aria-label="按平台筛选">
                <button
                  v-for="option in filterPlatforms"
                  :key="option.id"
                  type="button"
                  role="tab"
                  :aria-selected="ops.filterPlatform.value === option.id"
                  :class="{ active: ops.filterPlatform.value === option.id }"
                  @click="ops.filterPlatform.value = option.id; ops.currentPage.value = 1"
                >
                  <span v-if="option.id !== 'all'" class="status-dot" :class="'plat-' + option.id"></span>
                  {{ option.label }}
                </button>
              </div>

              <div class="toolbar-right">
                <div class="search-wrap">
                  <AppIcon name="search" :size="14" class="search-ico" />
                  <input
                    v-model="ops.searchQuery.value"
                    type="search"
                    class="input input-sm search-field"
                    placeholder="搜索内容标题或产品…"
                    aria-label="搜索内容"
                    @input="ops.currentPage.value = 1"
                  />
                </div>
                <select v-model="ops.timeWindow.value" class="select select-sm toolbar-select" aria-label="时间范围" @change="ops.currentPage.value = 1">
                  <option value="7">近 7 天</option>
                  <option value="30">近 30 天</option>
                  <option value="all">全部时间</option>
                </select>
                <select v-model="ops.sortBy.value" class="select select-sm toolbar-select" aria-label="排序方式" @change="ops.currentPage.value = 1">
                  <option value="total">按 RQIC 总分</option>
                  <option value="views">按阅读 / 播放</option>
                  <option value="eng">按互动率</option>
                  <option value="date">按发布时间</option>
                </select>
              </div>
            </div>

            <div v-if="ops.filteredContents.value.length === 0" class="empty-block">
              <div class="empty-icon"><AppIcon name="search" :size="20" /></div>
              <div class="empty-title">{{ ops.scoredContents.value.length === 0 ? '还没有采集到内容' : '当前筛选下没有匹配内容' }}</div>
              <p class="empty-desc">
                {{ ops.scoredContents.value.length === 0 ? '请先在「账号与粉丝」里扫码连接平台，或点击右上角「立即同步」。' : '尝试切换平台、放宽时间范围或清空搜索关键词。' }}
              </p>
              <button v-if="ops.scoredContents.value.length > 0" type="button" class="btn btn-secondary btn-sm" @click="ops.resetFilters()">重置筛选</button>
            </div>

            <template v-else>
              <div class="table-scroll">
                <table class="data-table">
                  <thead>
                    <tr>
                      <th style="min-width: 260px">内容</th>
                      <th>平台</th>
                      <th class="th-num" title="小红书 / 公众号为阅读数，抖音为播放数">阅读 / 播放</th>
                      <th class="th-num" title="(点赞 + 收藏 + 评论 + 分享) / 阅读或播放">互动表现</th>
                      <th title="R 触达 25% · Q 质量 30% · I 互动 30% · C 转化 15%">R / Q / I / C</th>
                      <th class="th-num">总分</th>
                      <th>数据来源</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr
                      v-for="item in ops.pagedContents.value"
                      :key="item.uid"
                      class="is-clickable"
                      tabindex="0"
                      @click="ops.selectedItem.value = item"
                      @keydown.enter="ops.selectedItem.value = item"
                      @keydown.space.prevent="ops.selectedItem.value = item"
                    >
                      <td>
                        <div class="content-cell">
                          <button type="button" class="thumb-btn" title="点击更换封面" @click.stop="ops.openCoverPicker(item)">
                            <img v-if="item.cover" :src="item.cover" :alt="item.title" loading="lazy" />
                            <span v-else class="thumb-placeholder"><AppIcon name="image" :size="15" /></span>
                            <span class="thumb-edit-mask"><AppIcon name="pen" :size="12" /></span>
                          </button>
                          <div class="content-copy">
                            <div class="content-title">{{ item.title }}</div>
                            <div class="content-sub num">
                              <span>{{ formatShortDate(item.date) }}</span>
                              <span>· {{ contentKindLabel(item.platform) }}</span>
                              <span v-if="item.coverProductName" class="product-chip">{{ item.coverProductName }}</span>
                            </div>
                          </div>
                        </div>
                      </td>
                      <td>
                        <span class="plat-pill">
                          <span class="status-dot" :class="'plat-' + item.platform"></span>
                          {{ ops.platformName(item.platform) }}
                        </span>
                      </td>
                      <td class="td-num"><strong>{{ formatNumber(item.views) }}</strong></td>
                      <td class="td-num">
                        <div class="eng-cell">
                          <strong>{{ formatRate(item.engRate) }}</strong>
                          <span class="eng-sub num">赞 {{ item.likes }} · 藏 {{ item.collects }} · 评 {{ item.comments }}</span>
                        </div>
                      </td>
                      <td>
                        <div class="rqic-mini" :title="rqicTooltip(item)">
                          <div v-for="dim in rqicMiniRows(item)" :key="dim.code" class="rqic-mini-row">
                            <span class="rqic-code mono">{{ dim.code }}</span>
                            <span class="rqic-mini-track">
                              <span class="rqic-mini-fill" :style="{ width: (dim.val ?? 0) + '%', background: dim.color }"></span>
                            </span>
                            <span class="rqic-val mono">{{ dim.val !== null ? dim.val : '—' }}</span>
                          </div>
                        </div>
                      </td>
                      <td class="td-num">
                        <span v-if="item.total !== null" class="score-inline">
                          <strong :class="scoreText(item.total)">{{ item.total }}</strong>
                          <span class="score-denom">/100</span>
                        </span>
                        <span v-else class="muted-dash">超 30 天</span>
                      </td>
                      <td>
                        <div class="source-cell">
                          <span>{{ sourcePlatformLabel(item.platform) }}</span>
                          <span class="source-time num">{{ formatCollectedTime(item.collectedAt) }}</span>
                        </div>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <div class="table-footer">
                <span class="table-footer-meta num">第 {{ ops.pageStart.value }}–{{ ops.pageEnd.value }} 条 · 共 {{ ops.filteredContents.value.length }} 条</span>
                <div class="pager">
                  <button type="button" class="btn btn-secondary btn-sm" :disabled="ops.currentPage.value <= 1" @click="ops.currentPage.value--">
                    <AppIcon name="chevron-left" :size="14" />
                    上一页
                  </button>
                  <span class="pager-page num">{{ ops.currentPage.value }} / {{ ops.totalPages.value }}</span>
                  <button type="button" class="btn btn-secondary btn-sm" :disabled="ops.currentPage.value >= ops.totalPages.value" @click="ops.currentPage.value++">
                    下一页
                    <AppIcon name="chevron-right" :size="14" />
                  </button>
                </div>
              </div>
            </template>
          </section>
        </template>

        <!-- ==================== Accounts ==================== -->
        <template v-else-if="ops.activeTab.value === 'accounts'">
          <section class="kpi-strip cols-3" aria-label="账号与粉丝汇总">
            <div class="kpi-cell">
              <div class="kpi-label"><span>已接入平台</span></div>
              <div class="kpi-value">{{ ops.connectedCount.value }}<span class="kpi-unit">/ {{ PLATFORMS.length }}</span></div>
              <div class="kpi-meta">扫码登录后自动采集创作者后台数据</div>
            </div>
            <div class="kpi-cell">
              <div class="kpi-label"><span>总粉丝数</span></div>
              <div class="kpi-value">{{ formatNumber(ops.totalFans.value) }}</div>
              <div class="kpi-meta">仅统计当前已连接平台</div>
            </div>
            <div class="kpi-cell">
              <div class="kpi-label"><span>最近同步时间</span></div>
              <div class="kpi-value" style="font-size: var(--text-lg)">{{ lastSyncLabel }}</div>
              <div class="kpi-meta">打开运营台超过 1 分钟会自动后台刷新</div>
            </div>
          </section>

          <div class="account-top">
            <section class="panel chart-panel">
              <div class="panel-head">
                <div class="panel-head-main">
                  <span class="panel-icon is-blue"><AppIcon name="pie" :size="15" /></span>
                  <div>
                    <h2 class="panel-title">粉丝平台分布</h2>
                    <p class="panel-sub">按已连接平台当前粉丝量占比统计</p>
                  </div>
                </div>
              </div>
              <div v-if="ops.totalFans.value > 0" class="panel-body donut-body">
                <DonutChart
                  :segments="fanSegments"
                  :size="148"
                  :thickness="14"
                  center-label="总粉丝"
                  :center-value="formatNumber(ops.totalFans.value)"
                />
                <ul class="share-list">
                  <li v-for="platform in connectedFanRows" :key="platform.id">
                    <span class="status-dot" :class="'plat-' + platform.id"></span>
                    <span class="share-name">{{ platform.name }}</span>
                    <span class="share-value num">{{ formatNumber(platform.fans) }}</span>
                    <span class="share-pct num">{{ Math.round((platform.fans / ops.totalFans.value) * 100) }}%</span>
                  </li>
                </ul>
              </div>
              <div v-else class="panel-body fan-empty-state-wrap">
                <div class="fan-empty-state">
                  <span class="empty-icon"><AppIcon name="users" :size="18" /></span>
                  <strong>暂无粉丝分布</strong>
                  <p>完成平台数据同步后，粉丝数会显示在这里。</p>
                </div>
              </div>
            </section>

            <section class="panel">
              <div class="panel-head">
                <div class="panel-head-main">
                  <span class="panel-icon is-green"><AppIcon name="link" :size="15" /></span>
                  <div>
                    <h2 class="panel-title">账号连接</h2>
                    <p class="panel-sub">扫码后即可自动发布与采集数据</p>
                  </div>
                </div>
              </div>
              <div class="account-rows">
                <article v-for="platform in ops.platformSummaries.value" :key="platform.id" class="account-row">
                  <div class="account-row-head">
                    <span class="status-dot" :class="'plat-' + platform.id"></span>
                    <strong>{{ platform.name }}</strong>
                    <span class="badge" :class="accountBadgeClass(platform.state)">{{ statusLabel(platform.state) }}</span>
                  </div>

                  <div class="account-row-metrics num">
                    <div><span>粉丝</span><strong>{{ platform.connected ? formatNumber(platform.fans) : '—' }}</strong></div>
                    <div><span>近 30 天内容</span><strong>{{ platform.connected ? platform.count + ' 条' : '—' }}</strong></div>
                    <div><span>{{ platform.viewLabel }}</span><strong>{{ platform.connected ? formatNumber(platform.views) : '—' }}</strong></div>
                  </div>

                  <div class="account-row-foot">
                    <button
                      type="button"
                      class="btn btn-sm"
                      :class="platform.connected ? 'btn-secondary' : 'btn-primary'"
                      :disabled="ops.connectingPid.value === platform.id"
                      @click="ops.handleConnect(platform.id)"
                    >
                      <AppIcon name="qr" :size="14" />
                      {{ ops.connectingPid.value === platform.id ? '打开中…' : platform.connected ? '重新扫码' : '扫码连接' }}
                    </button>
                    <button v-if="platform.connected" type="button" class="btn btn-ghost btn-sm" @click="ops.handleDisconnect(platform.id)">断开</button>
                  </div>

                  <p v-if="platform.message && !platform.connected" class="field-hint account-row-note">{{ platform.message }}</p>

                  <div v-if="platform.id === 'douyin' && ['qr_ready', 'qr_loading', 'waiting_scan'].includes(platform.state)" class="qr-box account-row-qr" role="status" aria-live="polite">
                    <span class="field-hint">{{ platform.message || '正在启动独立登录窗口' }}。请在独立窗口中扫码并完成验证。</span>
                    <a class="btn btn-sm btn-secondary" href="/login-browser" target="_blank" rel="noopener">重新打开独立登录窗口</a>
                  </div>
                  <div v-else-if="platform.qr" class="qr-box account-row-qr">
                    <img :src="platform.qr" :alt="platform.name + ' 登录二维码'" />
                    <span class="field-hint">请使用 {{ platform.name }} App 扫码确认登录</span>
                  </div>
                </article>
              </div>
            </section>
          </div>

          <section class="panel">
            <div class="panel-head">
              <div class="panel-head-main">
                <span class="panel-icon is-blue"><AppIcon name="grid" :size="15" /></span>
                <div>
                  <h2 class="panel-title">各平台可采集指标说明</h2>
                  <p class="panel-sub">如实展示创作者后台自动回传范围，不做无依据估算</p>
                </div>
              </div>
            </div>
            <div class="table-scroll">
              <table class="data-table">
                <thead>
                  <tr><th>指标维度</th><th>小红书</th><th>抖音</th><th>微信公众号</th></tr>
                </thead>
                <tbody>
                  <tr v-for="row in dataMatrix" :key="row.dim">
                    <td><strong>{{ row.dim }}</strong></td>
                    <td><span class="badge" :class="row.xhs === '自动采集' ? 'badge-ok' : ''">{{ row.xhs }}</span></td>
                    <td><span class="badge" :class="row.douyin === '自动采集' ? 'badge-ok' : ''">{{ row.douyin }}</span></td>
                    <td><span class="badge" :class="row.wechat === '自动采集' ? 'badge-ok' : ''">{{ row.wechat }}</span></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </template>

        <!-- ==================== Review ==================== -->
        <template v-else-if="ops.activeTab.value === 'review'">
          <div class="review-bar">
            <div>
              <h2 class="page-h1">周期复盘</h2>
              <p class="page-desc">按所选时间窗口对比内容表现，只陈述可计算的数据事实</p>
            </div>
            <div class="segmented">
              <button
                v-for="days in [7, 14, 30]"
                :key="days"
                type="button"
                :class="{ active: ops.reviewDays.value === days }"
                @click="ops.reviewDays.value = days"
              >
                近 {{ days }} 天
              </button>
            </div>
          </div>

          <section class="kpi-strip">
            <div class="kpi-cell">
              <div class="kpi-label"><span>近 {{ ops.reviewDays.value }} 天发布</span></div>
              <div class="kpi-value">{{ ops.reviewSummary.value.count }}<span class="kpi-unit">条</span></div>
              <div class="kpi-meta">
                上期 {{ ops.previousSummary.value.count }} 条
                <span class="kpi-delta" :class="deltaOf(ops.reviewSummary.value.count, ops.previousSummary.value.count).cls">
                  {{ deltaOf(ops.reviewSummary.value.count, ops.previousSummary.value.count).text }}
                </span>
              </div>
            </div>
            <div class="kpi-cell">
              <div class="kpi-label"><span>周期总阅读 / 播放</span></div>
              <div class="kpi-value">{{ formatNumber(ops.reviewSummary.value.views) }}</div>
              <div class="kpi-meta">
                条均 {{ ops.reviewSummary.value.count ? formatNumber(Math.round(ops.reviewSummary.value.views / ops.reviewSummary.value.count)) : '—' }}
                <span class="kpi-delta" :class="deltaOf(ops.reviewSummary.value.views, ops.previousSummary.value.views).cls">
                  {{ deltaOf(ops.reviewSummary.value.views, ops.previousSummary.value.views).text }}
                </span>
              </div>
            </div>
            <div class="kpi-cell">
              <div class="kpi-label"><span>周期总互动</span></div>
              <div class="kpi-value">{{ formatNumber(ops.reviewSummary.value.interactions) }}</div>
              <div class="kpi-meta">
                综合互动率 {{ formatRate(ops.reviewSummary.value.engRate) }}
                <span class="kpi-delta" :class="deltaOf(ops.reviewSummary.value.interactions, ops.previousSummary.value.interactions).cls">
                  {{ deltaOf(ops.reviewSummary.value.interactions, ops.previousSummary.value.interactions).text }}
                </span>
              </div>
            </div>
            <div class="kpi-cell">
              <div class="kpi-label"><span>周期均分</span></div>
              <div class="kpi-value">
                {{ ops.reviewSummary.value.avgScore ?? '—' }}<span v-if="ops.reviewSummary.value.avgScore !== null" class="kpi-unit">/ 100</span>
              </div>
              <div class="kpi-meta">
                涨粉 +{{ ops.reviewSummary.value.fansGain }}
                <span class="kpi-delta" :class="deltaOf(ops.reviewSummary.value.avgScore, ops.previousSummary.value.avgScore).cls">
                  {{ deltaOf(ops.reviewSummary.value.avgScore, ops.previousSummary.value.avgScore).text }}
                </span>
              </div>
            </div>
          </section>

          <section class="panel chart-panel">
            <div class="panel-head">
              <div class="panel-head-main">
                <span class="panel-icon is-red"><AppIcon name="activity" :size="15" /></span>
                <div>
                  <h2 class="panel-title">本期 vs 上期阅读走势</h2>
                  <p class="panel-sub">按自然日对齐，D1 为窗口首日</p>
                </div>
              </div>
            </div>
            <div class="panel-body">
              <ColumnChart
                :labels="ops.reviewDaily.value.labels"
                :series="ops.reviewDaily.value.series"
                :height="190"
              />
            </div>
          </section>

          <div class="review-split">
            <section class="panel">
              <div class="panel-head">
                <div class="panel-head-main">
                  <span class="panel-icon is-green"><AppIcon name="trend-up" :size="15" /></span>
                  <div>
                    <h2 class="panel-title">表现突出</h2>
                    <p class="panel-sub">周期内综合得分最高的内容</p>
                  </div>
                </div>
                <span class="badge badge-ok">Top {{ ops.reviewBest.value.length }}</span>
              </div>
              <div v-if="ops.reviewBest.value.length === 0" class="empty-block">
                <p class="empty-desc">近 {{ ops.reviewDays.value }} 天还没有足够的内容用于排行。</p>
              </div>
              <ul v-else class="rank-list">
                <li v-for="(item, index) in ops.reviewBest.value" :key="item.uid">
                  <button type="button" class="rank-row" @click="ops.selectedItem.value = item">
                    <span class="rank-idx mono">{{ String(index + 1).padStart(2, '0') }}</span>
                    <span class="rank-copy">
                      <span class="content-title">{{ item.title }}</span>
                      <span class="content-sub num">{{ ops.platformName(item.platform) }} · 阅读 {{ formatNumber(item.views) }} · 互动率 {{ formatRate(item.engRate) }}</span>
                    </span>
                    <strong class="num" :class="scoreText(item.total)">{{ item.total ?? '—' }}</strong>
                  </button>
                </li>
              </ul>
            </section>

            <section class="panel">
              <div class="panel-head">
                <div class="panel-head-main">
                  <span class="panel-icon is-amber"><AppIcon name="trend-down" :size="15" /></span>
                  <div>
                    <h2 class="panel-title">待优化内容</h2>
                    <p class="panel-sub">相对表现偏弱，适合复盘封面与开头钩子</p>
                  </div>
                </div>
                <span class="badge badge-warn">{{ ops.reviewLagging.value.length }} 条</span>
              </div>
              <div v-if="ops.reviewLagging.value.length === 0" class="empty-block">
                <p class="empty-desc">
                  {{ ops.reviewContents.value.length <= 1 ? '需要至少 2 条周期内容才能做高低对比。' : '当前周期暂无明显落后条目。' }}
                </p>
              </div>
              <ul v-else class="rank-list">
                <li v-for="(item, index) in ops.reviewLagging.value" :key="item.uid">
                  <button type="button" class="rank-row" @click="ops.selectedItem.value = item">
                    <span class="rank-idx mono">{{ String(index + 1).padStart(2, '0') }}</span>
                    <span class="rank-copy">
                      <span class="content-title">{{ item.title }}</span>
                      <span class="content-sub num">{{ ops.platformName(item.platform) }} · 阅读 {{ formatNumber(item.views) }} · 互动率 {{ formatRate(item.engRate) }}</span>
                    </span>
                    <strong class="num" :class="scoreText(item.total)">{{ item.total ?? '—' }}</strong>
                  </button>
                </li>
              </ul>
            </section>
          </div>

          <section class="panel">
            <div class="panel-head">
              <div class="panel-head-main">
                <span class="panel-icon is-violet"><AppIcon name="chart" :size="15" /></span>
                <div>
                  <h2 class="panel-title">平台横向对比</h2>
                  <p class="panel-sub">近 {{ ops.reviewDays.value }} 天各平台发布量与平均表现</p>
                </div>
              </div>
            </div>
            <div class="table-scroll">
              <table class="data-table comparison-table">
                <thead>
                  <tr>
                    <th>平台</th>
                    <th class="th-num">发布条数</th>
                    <th class="th-num">阅读 / 播放</th>
                    <th class="th-num">互动率</th>
                    <th class="th-num">单条涨粉合计</th>
                    <th class="th-num">平均总分</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in ops.reviewPlatformRows.value" :key="row.id">
                    <td>
                      <span class="plat-pill">
                        <span class="status-dot" :class="'plat-' + row.id"></span>
                        {{ row.name }}
                      </span>
                    </td>
                    <td class="td-num">{{ row.count }}</td>
                    <td class="td-num">{{ formatNumber(row.views) }}</td>
                    <td class="td-num">{{ row.count ? formatRate(row.engRate) : '—' }}</td>
                    <td class="td-num">{{ row.count ? row.fansGain : '—' }}</td>
                    <td class="td-num"><strong>{{ row.avgScore ?? '—' }}</strong></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          <section class="panel panel-pad">
            <div class="panel-head-main" style="margin-bottom: 12px">
              <span class="panel-icon is-amber"><AppIcon name="info" :size="15" /></span>
              <div>
                <h2 class="panel-title">事实归纳</h2>
                <p class="panel-sub">基于当前采集到的真实数据生成</p>
              </div>
            </div>
            <ul class="fact-list">
              <li v-for="(fact, index) in ops.reviewFacts.value" :key="index">{{ fact }}</li>
            </ul>
          </section>
        </template>
      </div>
    </div>

    <!-- ==================== Detail Drawer ==================== -->
    <Teleport to="body">
      <div v-if="ops.selectedItem.value" class="drawer-scrim" @click.self="ops.selectedItem.value = null">
        <aside
          ref="drawerRef"
          class="drawer-panel"
          role="dialog"
          aria-modal="true"
          aria-labelledby="drawer-title"
          tabindex="-1"
        >
          <header class="modal-head">
            <div class="plat-row-main">
              <span class="status-dot" :class="'plat-' + ops.selectedItem.value.platform"></span>
              <h2 id="drawer-title" class="panel-title">{{ ops.platformName(ops.selectedItem.value.platform) }} · 内容诊断</h2>
            </div>
            <button type="button" class="icon-btn" aria-label="关闭抽屉" @click="ops.selectedItem.value = null">
              <AppIcon name="close" :size="16" />
            </button>
          </header>
          <div class="drawer-body stack-lg">
            <div class="drawer-hero">
              <button type="button" class="drawer-cover" @click="ops.openCoverPicker(ops.selectedItem.value)">
                <img v-if="ops.selectedItem.value.cover" :src="ops.selectedItem.value.cover" :alt="ops.selectedItem.value.title" />
                <span v-else class="spotlight-cover-empty"><AppIcon name="image" :size="22" /><span>设置封面</span></span>
              </button>
              <div class="drawer-hero-copy">
                <h3>{{ ops.selectedItem.value.title }}</h3>
                <p class="field-hint num">发布日期：{{ ops.selectedItem.value.date || '未知' }}</p>
                <p v-if="ops.selectedItem.value.coverProductName" class="field-hint">关联商品：{{ ops.selectedItem.value.coverProductName }}</p>
                <button type="button" class="btn btn-secondary btn-sm" style="margin-top: 10px" @click="ops.openCoverPicker(ops.selectedItem.value)">
                  <AppIcon name="image" :size="14" />
                  更换产品封面
                </button>
              </div>
            </div>

            <div class="detail-metric-grid num">
              <div class="dm-box"><span>{{ ops.selectedItem.value.platform === 'douyin' ? '播放量' : '阅读量' }}</span><strong>{{ formatNumber(ops.selectedItem.value.views) }}</strong></div>
              <div class="dm-box"><span>点赞</span><strong>{{ formatNumber(ops.selectedItem.value.likes) }}</strong></div>
              <div class="dm-box"><span>收藏</span><strong>{{ formatNumber(ops.selectedItem.value.collects) }}</strong></div>
              <div class="dm-box"><span>评论</span><strong>{{ formatNumber(ops.selectedItem.value.comments) }}</strong></div>
              <div class="dm-box"><span>分享</span><strong>{{ formatNumber(ops.selectedItem.value.shares) }}</strong></div>
              <div class="dm-box"><span>涨粉</span><strong>{{ formatNumber(ops.selectedItem.value.fansGain) }}</strong></div>
            </div>

            <div class="panel panel-pad">
              <div class="drawer-score-head">
                <div>
                  <h3 class="panel-title">RQIC 评分拆解</h3>
                  <p class="panel-sub">平台内近 30 天分位与绝对基准混合计算</p>
                </div>
                <div class="drawer-score-val num">
                  <strong :class="scoreText(ops.selectedItem.value.total)">{{ ops.selectedItem.value.total ?? '—' }}</strong>
                  <span v-if="ops.selectedItem.value.total !== null">/100</span>
                </div>
              </div>
              <div class="rqic-detail-list" style="margin-top: 14px">
                <div v-for="dim in rqicDimensions(ops.selectedItem.value)" :key="dim.key" class="rqic-detail-row">
                  <div class="rqic-detail-head">
                    <span><strong>{{ dim.code }}</strong> {{ dim.label }} <em class="dim-weight">({{ dim.weight }})</em></span>
                    <span class="mono">{{ dim.value !== null ? dim.value : '缺失（不计扣分）' }}</span>
                  </div>
                  <div class="bar-track">
                    <div class="bar-fill" :style="{ width: (dim.value ?? 0) + '%', background: dim.color }"></div>
                  </div>
                </div>
              </div>
            </div>

            <div class="insight-box">
              <div class="insight-box-title">诊断与下一步建议</div>
              <p>{{ buildAdvice(ops.selectedItem.value) }}</p>
            </div>
          </div>
        </aside>
      </div>
    </Teleport>

    <!-- ==================== Cover Picker ==================== -->
    <Teleport to="body">
      <div v-if="ops.coverTarget.value" class="modal-scrim" @click.self="ops.closeCoverPicker()">
        <div ref="coverDialogRef" class="modal-box modal-lg" role="dialog" aria-modal="true" aria-labelledby="cover-title" tabindex="-1">
          <header class="modal-head">
            <div>
              <h2 id="cover-title" class="panel-title">更换内容封面</h2>
              <p class="panel-sub">{{ ops.coverTarget.value.title }}</p>
            </div>
            <button type="button" class="icon-btn" aria-label="关闭弹窗" @click="ops.closeCoverPicker()">
              <AppIcon name="close" :size="16" />
            </button>
          </header>

          <div class="modal-body">
            <div class="search-wrap" style="margin-bottom: 14px">
              <AppIcon name="search" :size="14" class="search-ico" />
              <input v-model="ops.coverQuery.value" type="search" class="input input-sm search-field" placeholder="按商品名或编号筛选素材库图片…" aria-label="筛选封面素材" />
            </div>

            <div v-if="ops.coversLoading.value" class="empty-block"><p class="empty-desc">正在读取商品素材库…</p></div>
            <div v-else-if="ops.filteredCoverOptions.value.length === 0" class="empty-block"><p class="empty-desc">素材库里还没有匹配的商品图。</p></div>
            <div v-else class="cover-grid">
              <button
                v-for="asset in ops.filteredCoverOptions.value"
                :key="asset.asset_id"
                type="button"
                class="cover-option"
                :class="{ selected: ops.coverTarget.value.coverAssetId === asset.asset_id }"
                :disabled="ops.savingCover.value"
                @click="ops.pickCover(asset.asset_id)"
              >
                <img :src="asset.url" :alt="asset.product_name" loading="lazy" />
                <span class="cover-option-meta">
                  <strong>{{ asset.product_name || asset.product_id }}</strong>
                  <span>{{ asset.role }}</span>
                </span>
              </button>
            </div>
          </div>

          <footer class="modal-foot">
            <button type="button" class="btn btn-ghost btn-sm" :disabled="ops.savingCover.value" @click="ops.pickCover('')">恢复自动匹配</button>
            <button type="button" class="btn btn-secondary btn-sm" @click="ops.closeCoverPicker()">取消</button>
          </footer>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import AppTopbar from '@/components/AppTopbar.vue'
import AnimatedNumber from '@/components/AnimatedNumber.vue'
import Sparkline from '@/components/charts/Sparkline.vue'
import TrendChart from '@/components/charts/TrendChart.vue'
import DonutChart from '@/components/charts/DonutChart.vue'
import RadarChart from '@/components/charts/RadarChart.vue'
import BarList from '@/components/charts/BarList.vue'
import ColumnChart from '@/components/charts/ColumnChart.vue'
import ScatterChart from '@/components/charts/ScatterChart.vue'
import { useOpsData } from '@/composables/useOpsData'
import { useOverlay } from '@/composables/useOverlay'
import { OPS_TABS, PLATFORMS } from '@/utils/constants'
import { formatCollectedTime, formatNumber, formatRate, formatShortDate } from '@/utils/format'

defineOptions({ name: 'OpsView' })
defineEmits(['open-menu', 'go-create'])

const ops = useOpsData()
const showMore = ref(false)
const tabRefs = ref([])
const drawerRef = ref(null)
const coverDialogRef = ref(null)

const filterPlatforms = [
  { id: 'all', label: '全部' },
  { id: 'xhs', label: '小红书' },
  { id: 'douyin', label: '抖音' },
  { id: 'wechat', label: '公众号' }
]

const dataMatrix = [
  { dim: '内容列表与阅读 / 播放', xhs: '自动采集', douyin: '自动采集', wechat: '自动采集' },
  { dim: '点赞 / 收藏 / 评论 / 分享', xhs: '自动采集', douyin: '自动采集', wechat: '部分支持' },
  { dim: '粉丝总量', xhs: '自动采集', douyin: '自动采集', wechat: '自动采集' },
  { dim: '单条涨粉归因', xhs: '自动采集', douyin: '自动采集', wechat: '平台未开放' },
  { dim: '流量来源与粉丝画像', xhs: '暂不支持', douyin: '暂不支持', wechat: '暂不支持' }
]

const dimensionRows = computed(() => {
  const average = ops.rqicAverage.value || {}
  return [
    { code: 'R', label: '触达表现', weight: '25%', value: average.r ?? null },
    { code: 'Q', label: '点击 / 完播质量', weight: '30%', value: average.q ?? null },
    { code: 'I', label: '加权互动率', weight: '30%', value: average.i ?? null },
    { code: 'C', label: '涨粉转化率', weight: '15%', value: average.c ?? null }
  ]
})

const connectedFanRows = computed(() =>
  ops.platformSummaries.value.filter((platform) => platform.connected)
)

const fanSegments = computed(() =>
  connectedFanRows.value
    .filter((platform) => platform.fans > 0)
    .map((platform) => ({ label: platform.name, value: platform.fans, color: platform.color }))
)

const lastSyncLabel = computed(() =>
  ops.latestCollectedIso.value ? `同步于 ${formatCollectedTime(ops.latestCollectedIso.value)}` : '尚未同步'
)

const interactionRate = computed(() => {
  const views = ops.windowTotals.value.views
  return views > 0 ? (ops.windowTotals.value.interactions / views) * 100 : 0
})

const topScore = computed(() => {
  const scored = ops.inWindowContents.value.filter((item) => item.total !== null)
  return scored.length ? Math.max(...scored.map((item) => item.total)) : null
})

const trendDelta = computed(() => {
  const values = ops.trendSeries.value[0]?.values || []
  const recent = values.slice(-7).reduce((sum, value) => sum + value, 0)
  const previous = values.slice(-14, -7).reduce((sum, value) => sum + value, 0)
  if (!previous) return { text: '近 7 天', cls: '' }
  const change = ((recent - previous) / previous) * 100
  return {
    text: `${change >= 0 ? '+' : ''}${change.toFixed(0)}% 周环比`,
    cls: change >= 0 ? 'is-up' : 'is-down'
  }
})

const interactionAria = computed(() => {
  const parts = ops.interactionBreakdown.value.map((item) => `${item.label} ${item.value}`)
  return `互动结构：${parts.join('，')}`
})

useOverlay(
  computed(() => Boolean(ops.selectedItem.value)),
  drawerRef,
  () => {
    ops.selectedItem.value = null
  }
)

useOverlay(ops.coverTarget, coverDialogRef, () => ops.closeCoverPicker())

function setTabRef(element, index) {
  if (element) tabRefs.value[index] = element
}

function onTabKey(event, index) {
  const keys = ['ArrowLeft', 'ArrowRight', 'Home', 'End']
  if (!keys.includes(event.key)) return
  event.preventDefault()
  const last = OPS_TABS.length - 1
  let next = index
  if (event.key === 'ArrowLeft') next = index === 0 ? last : index - 1
  if (event.key === 'ArrowRight') next = index === last ? 0 : index + 1
  if (event.key === 'Home') next = 0
  if (event.key === 'End') next = last
  ops.activeTab.value = OPS_TABS[next].id
  nextTick(() => tabRefs.value[next]?.focus())
}

function sharePct(value, base) {
  const total = Number(base) || 0
  return total > 0 ? Math.round((Number(value) / total) * 100) : 0
}

function stackWidth(value) {
  const total = ops.windowTotals.value.interactions || 1
  return `${Math.max(0, (value / total) * 100).toFixed(1)}%`
}

function deltaOf(current, previous) {
  if (current == null || previous == null || previous === 0) return { text: '', cls: '' }
  const change = ((current - previous) / previous) * 100
  if (!Number.isFinite(change)) return { text: '', cls: '' }
  const sign = change > 0 ? '+' : ''
  return {
    text: `${sign}${change.toFixed(0)}% vs 上期`,
    cls: change > 0 ? 'is-up' : change < 0 ? 'is-down' : ''
  }
}

function statusLabel(state) {
  return (
    {
      connected: '已连接',
      qr_ready: '等待扫码',
      qr_loading: '正在加载二维码',
      waiting_scan: '等待扫码',
      expired: '二维码已过期',
      error: '连接异常',
      disconnected: '未连接'
    }[state] || '未连接'
  )
}

function accountBadgeClass(state) {
  if (state === 'connected') return 'badge-ok'
  if (['qr_ready', 'qr_loading', 'waiting_scan'].includes(state)) return 'badge-info'
  if (['error', 'expired'].includes(state)) return 'badge-danger'
  return ''
}

function contentKindLabel(pid) {
  if (pid === 'douyin') return '短视频 / 图文'
  if (pid === 'wechat') return '公众号图文'
  return '图文笔记'
}

function sourcePlatformLabel(pid) {
  if (pid === 'xhs') return '小红书创作服务平台'
  if (pid === 'douyin') return '抖音创作者中心'
  return '微信公众平台'
}

function scoreText(score) {
  if (score == null) return ''
  if (score >= 75) return 'score-high'
  if (score >= 50) return 'score-mid'
  return 'score-low'
}

function scoreBadge(score) {
  if (score >= 75) return 'badge-ok'
  if (score >= 50) return 'badge-info'
  return 'badge-warn'
}

function scoreTier(score) {
  if (score >= 75) return '表现优秀'
  if (score >= 50) return '稳健'
  return '待提升'
}

function rqicDimensions(item) {
  return [
    { key: 'r', code: 'R', label: '触达表现', weight: '25%', value: item.r, color: 'var(--chart-1)' },
    { key: 'q', code: 'Q', label: '点击 / 完播质量', weight: '30%', value: item.q, color: 'var(--chart-2)' },
    { key: 'i', code: 'I', label: '加权互动率', weight: '30%', value: item.i, color: 'var(--chart-3)' },
    { key: 'c', code: 'C', label: '涨粉转化率', weight: '15%', value: item.c, color: 'var(--chart-4)' }
  ]
}

function rqicMiniRows(item) {
  return rqicDimensions(item).map((dim) => ({ ...dim, val: dim.value }))
}

function rqicTooltip(item) {
  const format = (value) => (value == null ? '—' : value)
  return `R 触达: ${format(item.r)} | Q 质量: ${format(item.q)} | I 互动: ${format(item.i)} | C 转化: ${format(item.c)}`
}

function buildAdvice(item) {
  if (!item) return ''
  if (item.views < 50 && item.interactions === 0) {
    return '目前处于冷启动阶段（阅读量较低且暂无互动），建议先观察 24–48 小时流量推送，同时检查标题是否包含核心痛点词与清晰的产品首图。'
  }
  if (item.engRate < 1) {
    return `当前互动率为 ${formatRate(item.engRate)}，有一定曝光但互动偏弱；可在正文前 3 行强化对比场景，并在末尾加入轻量化提问引导评论或收藏。`
  }
  if (item.fansGain === 0 && item.views >= 100) {
    return '内容阅读与互动表现正常，但尚未带来直接涨粉；可在结尾补充系列预告或同品类对比清单，提高主页关注转化。'
  }
  return `当前阅读 ${formatNumber(item.views)}、互动率 ${formatRate(item.engRate)}，整体表现健康，可沿用该选题角度继续拓展同系列卖点。`
}
</script>

<style scoped>
.demo-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  padding: 0 10px;
  border: 1px solid var(--border);
  border-radius: var(--r-sm);
  background: var(--bg-surface);
  color: var(--ink-3);
  font-size: var(--text-2xs);
  font-weight: 600;
  white-space: nowrap;
}

.demo-chip:hover {
  border-color: var(--border-strong);
  color: var(--ink);
}

.demo-chip.is-on {
  border-color: var(--accent-border);
  background: var(--accent-soft);
  color: var(--accent-strong);
}

.conn-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  padding: 0 10px;
  border: 1px solid var(--border);
  border-radius: var(--r-sm);
  background: var(--bg-surface);
  color: var(--ink-2);
  font-size: var(--text-2xs);
  font-weight: 600;
  white-space: nowrap;
}

.conn-chip:hover {
  border-color: var(--border-strong);
}

.ops-alert {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 14px;
  border-radius: var(--r-md);
  background: var(--danger-soft);
  border: 1px solid var(--danger-border);
  color: var(--danger);
  font-size: var(--text-sm);
}

.ops-alert-copy {
  display: flex;
  align-items: center;
  gap: 8px;
}

.kpi-value-row {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 10px;
}

.kpi-value-row .kpi-value {
  margin-top: 6px;
}

.empty-panel {
  padding: 8px;
}

/* ------------------------------- Hero ---------------------------------- */
.ops-hero {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  flex-wrap: wrap;
  padding: 18px 22px;
  border: 1px solid var(--border);
  border-radius: var(--r-lg);
  background: var(--bg-surface);
  overflow: hidden;
}

.ops-hero::after {
  content: "";
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 3px;
  background: var(--accent);
  pointer-events: none;
}

.hero-orb {
  display: none;
}

.hero-orb-a {
  width: 220px;
  height: 220px;
  right: -40px;
  top: -100px;
  background: rgba(216, 56, 47, 0.2);
  animation: float-y 9s ease-in-out infinite;
}

.hero-orb-b {
  width: 190px;
  height: 190px;
  right: 160px;
  bottom: -120px;
  background: rgba(27, 95, 193, 0.16);
  animation: float-y 11s ease-in-out infinite reverse;
}

.hero-main {
  position: relative;
  z-index: 1;
  min-width: 0;
}

.hero-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: var(--text-2xs);
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--accent-strong);
}

.hero-pulse {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--accent);
  animation: none;
}

.hero-title {
  margin-top: 6px;
  font-size: clamp(20px, 2vw, 25px);
  font-weight: 700;
  letter-spacing: -0.035em;
  line-height: 1.2;
}

.hero-sub {
  margin-top: 5px;
  font-size: var(--text-sm);
  color: var(--ink-2);
}

.hero-actions {
  display: flex;
  gap: 8px;
  margin-top: 12px;
  flex-wrap: wrap;
}

.hero-stats {
  position: relative;
  z-index: 1;
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.hero-stat {
  min-width: 98px;
  padding: 10px 13px;
  border-radius: var(--r-md);
  background: var(--bg-subtle);
  border: 1px solid var(--border-subtle);
  box-shadow: none;
}

.hero-stat span {
  display: block;
  font-size: var(--text-2xs);
  color: var(--ink-3);
}

.hero-stat strong {
  display: block;
  margin-top: 2px;
  font-size: 20px;
  font-weight: 700;
  letter-spacing: -0.025em;
}

/* -------------------------------- KPI ---------------------------------- */
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}

.kpi-card {
  position: relative;
  padding: 12px 16px 11px;
  background: var(--bg-surface);
  border: 1px solid var(--border);
  border-radius: var(--r-lg);
  overflow: hidden;
  transition: border-color 220ms var(--ease), box-shadow 220ms var(--ease);
}

.kpi-card::before {
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  top: 0;
  height: 2px;
  background: var(--accent);
  transform: scaleX(1);
  transform-origin: left;
}

.kpi-card.is-blue::before {
  background: var(--border-strong);
}

.kpi-card.is-green::before {
  background: var(--border-strong);
}

.kpi-card.is-amber::before {
  background: var(--border-strong);
}

.kpi-card:hover {
  box-shadow: var(--shadow-sm);
  border-color: var(--border-strong);
}

.kpi-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.kpi-icon {
  width: 26px;
  height: 26px;
  border-radius: 8px;
  display: grid;
  place-items: center;
  background: var(--bg-inset);
  color: var(--ink-2);
}

.kpi-icon.is-red {
  background: var(--accent-soft);
  color: var(--accent-strong);
}

.kpi-icon.is-blue {
  background: var(--bg-inset);
  color: var(--ink-2);
}

.kpi-icon.is-green {
  background: var(--bg-inset);
  color: var(--ink-2);
}

.kpi-icon.is-amber {
  background: var(--bg-inset);
  color: var(--ink-2);
}

.kpi-card .kpi-label {
  font-size: var(--text-xs);
  color: var(--ink-3);
}

.kpi-card .kpi-value {
  margin-top: 3px;
  font-size: 27px;
  font-weight: 700;
  letter-spacing: -0.035em;
  line-height: 1.1;
  display: flex;
  align-items: baseline;
  gap: 4px;
}

.kpi-card-bottom {
  margin-top: 7px;
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 8px;
  min-height: 22px;
}

.kpi-card-bottom .kpi-meta {
  margin-top: 0;
  font-size: 10.5px;
  color: var(--ink-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.kpi-trend {
  font-size: var(--text-2xs);
  font-weight: 700;
  color: var(--ink-3);
  white-space: nowrap;
}

.kpi-trend.is-up {
  color: var(--ok);
}

.kpi-trend.is-down {
  color: var(--danger);
}

/* ------------------------------ Panel head ------------------------------ */
.panel-head-main {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  min-width: 0;
}

.panel-icon {
  width: 30px;
  height: 30px;
  border-radius: 9px;
  display: grid;
  place-items: center;
  flex: none;
  background: var(--bg-inset);
  color: var(--ink-2);
}

.panel-icon.is-red {
  background: var(--accent-soft);
  color: var(--accent-strong);
}

.panel-icon.is-blue {
  background: var(--bg-inset);
  color: var(--ink-2);
}

.panel-icon.is-green {
  background: var(--bg-inset);
  color: var(--ink-2);
}

.panel-icon.is-amber {
  background: var(--bg-inset);
  color: var(--ink-2);
}

.panel-icon.is-violet {
  background: var(--bg-inset);
  color: var(--ink-2);
}

.chart-panel {
  position: relative;
  overflow: hidden;
}

.chart-panel::before {
  display: none;
}

.ops-grid {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: 14px;
}

/* -------------------------------- More toggle -------------------------- */
.more-toggle {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  margin-top: 4px;
  padding: 12px 18px;
  border: 1px dashed var(--border-strong);
  border-radius: var(--r-lg);
  background: var(--bg-surface);
  color: var(--ink-2);
  cursor: pointer;
  text-align: left;
  transition:
    border-color var(--dur) var(--ease),
    background var(--dur) var(--ease),
    box-shadow var(--dur) var(--ease);
}

.more-toggle:hover,
.more-toggle:focus-visible {
  border-color: var(--accent);
  background: var(--accent-soft);
  box-shadow: var(--shadow-sm);
}

.more-toggle[aria-expanded="true"] {
  border-style: solid;
  border-color: var(--accent);
  background: var(--accent-soft);
}

.more-toggle-icon {
  width: 28px;
  height: 28px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 8px;
  background: var(--bg-surface);
  color: var(--accent-strong);
  box-shadow: var(--shadow-xs);
}

.more-toggle-icon :deep(svg) {
  transition: transform var(--dur) var(--ease);
}

.more-toggle-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  flex: 1;
}

.more-toggle-copy strong {
  font-size: var(--text-sm);
  font-weight: 650;
  color: var(--ink);
}

.more-toggle-copy > span {
  font-size: var(--text-2xs);
  color: var(--ink-3);
}

.more-toggle-count {
  flex: none;
  padding: 3px 10px;
  border-radius: var(--r-pill);
  background: var(--bg-surface);
  border: 1px solid var(--border);
  font-size: var(--text-2xs);
  font-weight: 600;
  color: var(--ink-3);
}

.more-section {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding-top: 14px;
}

.more-enter-active,
.more-leave-active {
  transition:
    opacity 300ms var(--ease),
    transform 300ms var(--ease);
  transform-origin: top;
}

.more-enter-from,
.more-leave-to {
  opacity: 0;
  transform: translateY(-8px) scaleY(0.98);
}

.span-4 {
  grid-column: span 4;
}

.span-6 {
  grid-column: span 6;
}

.span-8 {
  grid-column: span 8;
}

.chart-panel {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.chart-panel .panel-body {
  flex: 1;
}

.donut-body {
  display: flex;
  align-items: center;
  gap: 20px;
  flex-wrap: wrap;
}

.fan-empty-state {
  width: 100%;
  min-height: 196px;
  display: grid;
  grid-template-rows: 44px auto auto;
  justify-items: center;
  align-content: center;
  gap: 10px;
  text-align: center;
}

.fan-empty-state-wrap {
  flex: 1;
  min-height: 232px;
  display: grid;
  place-items: center;
}

.fan-empty-state .empty-icon {
  width: 44px;
  height: 44px;
  margin: 0;
  border-radius: var(--r-lg);
}

.fan-empty-state strong {
  font-size: var(--text-sm);
  font-weight: 650;
  color: var(--ink-2);
}

.fan-empty-state p {
  max-width: 32ch;
  font-size: var(--text-xs);
  line-height: 1.55;
  color: var(--ink-3);
}

.share-list {
  list-style: none;
  flex: 1;
  min-width: 140px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.share-list li {
  display: grid;
  grid-template-columns: 8px minmax(0, 1fr) auto auto;
  align-items: center;
  gap: 8px;
  font-size: var(--text-xs);
}

.share-name {
  color: var(--ink-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.share-value {
  color: var(--ink);
  font-weight: 600;
}

.share-pct {
  color: var(--ink-3);
  min-width: 34px;
  text-align: right;
}

.legend-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex: none;
}

.radar-body {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 8px;
}

.radar-body > svg {
  width: min(260px, 100%);
  margin: 0 auto;
}

.dim-list {
  list-style: none;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px 16px;
}

.dim-list li {
  display: grid;
  grid-template-columns: 14px minmax(0, 1fr) auto;
  align-items: center;
  gap: 6px;
  font-size: var(--text-2xs);
}

.dim-code {
  color: var(--ink-4);
  font-weight: 700;
}

.dim-label {
  color: var(--ink-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dim-weight {
  display: none;
}

.dim-list strong {
  color: var(--ink);
  font-size: var(--text-xs);
}

.stack-bar {
  display: flex;
  height: 12px;
  border-radius: var(--r-pill);
  overflow: hidden;
  background: var(--bg-inset);
  gap: 2px;
}

.stack-seg {
  height: 100%;
  min-width: 2px;
  transition: width var(--dur-slow) var(--ease);
}

.interaction-list {
  list-style: none;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 14px;
}

.interaction-list li {
  display: grid;
  grid-template-columns: 8px minmax(0, 1fr) auto auto;
  align-items: center;
  gap: 6px;
  font-size: var(--text-2xs);
}

.interaction-list strong {
  font-size: var(--text-xs);
}

.panel-footnote {
  padding-top: 8px;
  border-top: 1px solid var(--border-subtle);
  font-size: var(--text-2xs);
  color: var(--ink-3);
}

.overview-split {
  display: grid;
  grid-template-columns: minmax(0, 7fr) minmax(320px, 5fr);
  gap: 16px;
  align-items: start;
}

.plat-list {
  list-style: none;
}

.plat-row {
  display: grid;
  grid-template-columns: minmax(140px, 1.2fr) minmax(240px, 1.6fr) auto;
  align-items: center;
  gap: 12px;
  padding: 14px 20px;
  border-bottom: 1px solid var(--border-subtle);
}

.plat-row:last-child {
  border-bottom: 0;
}

.plat-row-main {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.plat-row-title {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.plat-row-title strong {
  font-size: var(--text-sm);
}

.plat-row-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
}

.plat-stat {
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.plat-stat-k {
  font-size: var(--text-2xs);
  color: var(--ink-3);
}

.plat-stat strong {
  font-size: var(--text-sm);
}

.plat-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-xs);
  color: var(--ink-2);
  white-space: nowrap;
}

.spotlight-body {
  padding: 16px 20px 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.spotlight-top {
  display: flex;
  gap: 14px;
  align-items: flex-start;
}

.spotlight-cover {
  width: 92px;
  aspect-ratio: 3 / 4;
  flex: none;
  padding: 0;
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  background: var(--bg-inset);
  overflow: hidden;
}

.spotlight-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.spotlight-cover-empty {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  font-size: 10.5px;
  color: var(--ink-4);
}

.spotlight-info {
  min-width: 0;
  flex: 1;
}

.spotlight-badges {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.spotlight-title {
  margin-top: 6px;
  font-size: var(--text-md);
  font-weight: 650;
  line-height: 1.4;
}

.spotlight-product {
  margin-top: 2px;
  font-size: var(--text-2xs);
  color: var(--ink-3);
}

.spotlight-score-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-top: 8px;
}

.spotlight-score-num {
  font-size: 26px;
  font-weight: 700;
  letter-spacing: -0.03em;
  line-height: 1;
}

.spotlight-score-meta {
  font-size: var(--text-2xs);
  color: var(--ink-3);
}

.spotlight-metrics {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  padding: 10px;
  border-radius: var(--r-md);
  background: var(--bg-subtle);
}

.sm-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.sm-item span {
  font-size: var(--text-2xs);
  color: var(--ink-3);
}

.sm-item strong {
  font-size: var(--text-base);
}

.rqic-detail-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.rqic-detail-row {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.rqic-detail-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: var(--text-2xs);
  color: var(--ink-2);
}

.rqic-detail-head strong {
  color: var(--ink);
}

.dim-weight {
  font-style: normal;
  color: var(--ink-4);
}

.bar-track {
  height: 6px;
  border-radius: var(--r-pill);
  background: var(--bg-inset);
  overflow: hidden;
}

.bar-fill {
  height: 100%;
  border-radius: var(--r-pill);
  transition: width var(--dur-slow) var(--ease);
}

.insight-box {
  padding: 12px 14px;
  border-radius: var(--r-md);
  background: var(--bg-subtle);
  border: 1px solid var(--border-subtle);
}

.insight-box-title {
  font-size: var(--text-2xs);
  font-weight: 650;
  color: var(--ink-3);
  margin-bottom: 4px;
}

.insight-box p {
  font-size: var(--text-xs);
  line-height: 1.65;
  color: var(--ink-2);
}

.spotlight-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

/* Contents */
.table-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--border-subtle);
  flex-wrap: wrap;
}

.toolbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.toolbar-select {
  width: auto;
  min-width: 112px;
}

.content-cell {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.thumb-btn {
  position: relative;
  width: 40px;
  height: 40px;
  flex: none;
  padding: 0;
  border: 1px solid var(--border);
  border-radius: var(--r-sm);
  background: var(--bg-inset);
  overflow: hidden;
}

.thumb-btn img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.thumb-placeholder {
  width: 100%;
  height: 100%;
  display: grid;
  place-items: center;
  color: var(--ink-4);
}

.thumb-edit-mask {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  background: rgba(17, 24, 39, 0.55);
  color: #fff;
  opacity: 0;
  transition: opacity var(--dur) var(--ease);
}

.thumb-btn:hover .thumb-edit-mask,
.thumb-btn:focus-visible .thumb-edit-mask {
  opacity: 1;
}

.content-copy {
  min-width: 0;
}

.content-title {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 340px;
}

.content-sub {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-top: 3px;
  font-size: var(--text-2xs);
  color: var(--ink-3);
  white-space: nowrap;
}

.product-chip {
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--bg-inset);
  color: var(--ink-3);
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 140px;
}

.eng-cell {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 1px;
}

.eng-sub {
  font-size: 10.5px;
  color: var(--ink-4);
}

.rqic-mini {
  display: flex;
  flex-direction: column;
  gap: 3px;
  width: 108px;
}

.rqic-mini-row {
  display: grid;
  grid-template-columns: 10px minmax(0, 1fr) 20px;
  align-items: center;
  gap: 5px;
}

.rqic-code {
  font-size: 9.5px;
  color: var(--ink-4);
}

.rqic-mini-track {
  height: 4px;
  border-radius: var(--r-pill);
  background: var(--bg-inset);
  overflow: hidden;
}

.rqic-mini-fill {
  display: block;
  height: 100%;
  border-radius: var(--r-pill);
}

.rqic-val {
  font-size: 9.5px;
  color: var(--ink-3);
  text-align: right;
}

.score-inline {
  display: inline-flex;
  align-items: baseline;
  gap: 1px;
}

.score-inline strong {
  font-size: var(--text-md);
  font-weight: 700;
}

.score-high {
  color: var(--ok);
}

.score-mid {
  color: var(--ink);
}

.score-low {
  color: var(--warn);
}

.score-denom {
  font-size: 10px;
  color: var(--ink-4);
}

.muted-dash {
  font-size: var(--text-2xs);
  color: var(--ink-4);
}

.source-cell {
  display: flex;
  flex-direction: column;
  gap: 1px;
  font-size: var(--text-2xs);
  color: var(--ink-3);
}

.source-time {
  color: var(--ink-4);
}

.table-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 12px 16px;
  border-top: 1px solid var(--border-subtle);
  flex-wrap: wrap;
}

.table-footer-meta {
  font-size: var(--text-xs);
  color: var(--ink-3);
}

.pager {
  display: flex;
  align-items: center;
  gap: 8px;
}

.pager-page {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ink-2);
  padding: 0 6px;
}

/* Accounts */
.account-top {
  display: grid;
  grid-template-columns: minmax(280px, 4fr) minmax(0, 8fr);
  gap: 16px;
  align-items: start;
}

.account-rows {
  display: flex;
  flex-direction: column;
}

.account-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px 20px;
  padding: 16px 20px;
  border-bottom: 1px solid var(--border-subtle);
}

.account-row:last-child {
  border-bottom: 0;
}

.account-row-head {
  grid-column: 1;
  grid-row: 1;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  min-width: 0;
}

.account-row-head strong {
  font-size: var(--text-sm);
}

.account-row-metrics {
  grid-column: 1 / -1;
  grid-row: 2;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  padding: 10px 14px;
  border-radius: var(--r-sm);
  background: var(--bg-subtle);
}

.account-row-metrics > div {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.account-row-metrics span {
  font-size: 10.5px;
  color: var(--ink-3);
  white-space: nowrap;
}

.account-row-metrics strong {
  font-size: var(--text-base);
  white-space: nowrap;
}

.account-row-foot {
  grid-column: 2;
  grid-row: 1;
  display: flex;
  align-items: center;
  gap: 6px;
  justify-content: flex-end;
}

.account-row-note {
  grid-column: 1 / -1;
}

.account-row-qr {
  grid-column: 1 / -1;
  align-self: start;
}

.comparison-table {
  table-layout: fixed;
}

.comparison-table th:first-child,
.comparison-table td:first-child {
  width: 22%;
  text-align: left;
}

.comparison-table th:not(:first-child),
.comparison-table td:not(:first-child) {
  text-align: center;
}

.comparison-table th {
  padding-top: 12px;
  padding-bottom: 12px;
}

.comparison-table td {
  padding-top: 14px;
  padding-bottom: 14px;
}

.qr-box {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 10px;
  border-radius: var(--r-md);
  border: 1px dashed var(--border-strong);
}

.qr-box img {
  width: 140px;
  height: 140px;
  object-fit: contain;
}

/* Review */
.review-bar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.review-split {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.rank-list {
  list-style: none;
}

.rank-row {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 12px 18px;
  border: 0;
  border-bottom: 1px solid var(--border-subtle);
  background: transparent;
  text-align: left;
  transition: background var(--dur-fast) var(--ease);
}

.rank-list li:last-child .rank-row {
  border-bottom: 0;
}

.rank-row:hover {
  background: var(--bg-subtle);
}

.rank-idx {
  font-size: var(--text-2xs);
  font-weight: 700;
  color: var(--ink-4);
  width: 22px;
  flex: none;
}

.rank-copy {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.rank-copy .content-title {
  max-width: none;
}

.fact-list {
  padding-left: 18px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  font-size: var(--text-sm);
  color: var(--ink-2);
  line-height: 1.65;
}

/* Drawer & cover picker */
.drawer-hero {
  display: flex;
  gap: 16px;
  align-items: flex-start;
}

.drawer-cover {
  width: 96px;
  aspect-ratio: 3 / 4;
  flex: none;
  padding: 0;
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  background: var(--bg-inset);
  overflow: hidden;
}

.drawer-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.drawer-hero-copy {
  flex: 1;
  min-width: 0;
}

.drawer-hero-copy h3 {
  font-size: var(--text-md);
  line-height: 1.4;
  margin-bottom: 6px;
}

.detail-metric-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
}

.dm-box {
  padding: 10px 12px;
  border-radius: var(--r-md);
  border: 1px solid var(--border);
  background: var(--bg-subtle);
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.dm-box span {
  font-size: 10.5px;
  color: var(--ink-3);
}

.dm-box strong {
  font-size: var(--text-lg);
}

.drawer-score-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.drawer-score-val {
  font-size: var(--text-xl);
  font-weight: 700;
}

.drawer-score-val span {
  font-size: var(--text-2xs);
  color: var(--ink-3);
  font-weight: 500;
}

.cover-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(124px, 1fr));
  gap: 10px;
  max-height: 360px;
  overflow-y: auto;
  padding-right: 4px;
}

.cover-option {
  padding: 6px;
  border: 1.5px solid var(--border);
  border-radius: var(--r-md);
  background: var(--bg-surface);
  display: flex;
  flex-direction: column;
  gap: 6px;
  text-align: left;
  transition:
    border-color var(--dur) var(--ease),
    background var(--dur) var(--ease);
}

.cover-option:hover {
  border-color: var(--border-strong);
  background: var(--bg-subtle);
}

.cover-option.selected {
  border-color: var(--accent);
  background: var(--accent-soft);
}

.cover-option img {
  width: 100%;
  aspect-ratio: 1;
  object-fit: cover;
  border-radius: var(--r-sm);
  background: var(--bg-inset);
}

.cover-option-meta {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.cover-option-meta strong {
  font-size: var(--text-xs);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cover-option-meta span {
  font-size: 10.5px;
  color: var(--ink-3);
}

@media (max-width: 1280px) {
  .span-4 {
    grid-column: span 6;
  }

  .span-8 {
    grid-column: span 12;
  }
}

@media (max-width: 1180px) {
  .overview-split,
  .account-top {
    grid-template-columns: 1fr;
  }

  .kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 900px) {
  .span-4,
  .span-6 {
    grid-column: span 12;
  }

  .ops-hero {
    padding: 20px;
  }

  .hero-stats {
    width: 100%;
  }

  .hero-stat {
    flex: 1;
    min-width: 0;
  }

  .review-split {
    grid-template-columns: 1fr;
  }

  .account-row-foot {
    justify-content: flex-start;
  }

  .plat-row {
    grid-template-columns: 1fr auto;
    row-gap: 8px;
  }

  .plat-row-stats {
    grid-column: 1 / -1;
  }

  .conn-chip {
    display: none;
  }
}

@media (max-width: 560px) {
  .account-row {
    grid-template-columns: minmax(0, 1fr);
    align-items: start;
    gap: 12px;
    padding: 14px 16px;
  }

  .account-row-head,
  .account-row-foot,
  .account-row-metrics,
  .account-row-note,
  .account-row-qr {
    grid-column: 1;
  }

  .account-row-head { grid-row: 1; }
  .account-row-foot { grid-row: 2; }
  .account-row-metrics { grid-row: 3; }

  .comparison-table {
    min-width: 620px;
  }
}

@media (max-width: 560px) {
  .demo-chip span:last-child {
    display: none;
  }

  .kpi-grid {
    grid-template-columns: 1fr;
  }

  .kpi-card .kpi-value {
    font-size: 26px;
  }

  .hero-title {
    font-size: 22px;
  }

  .hero-actions .btn {
    flex: 1;
  }

  .toolbar-right {
    width: 100%;
  }

  .search-wrap {
    flex: 1;
  }

  .toolbar-select {
    flex: 1;
    min-width: 0;
  }

  .content-title {
    max-width: 190px;
  }
}
</style>
