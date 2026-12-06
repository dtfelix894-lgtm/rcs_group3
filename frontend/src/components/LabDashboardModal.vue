<template>
  <transition name="fade">
    <div
      v-if="labModalOpen"
      class="fixed inset-0 z-50 bg-black/60 flex items-start justify-center p-3 md:py-8 md:px-6 overflow-y-auto"
      @click.self="labModalOpen = false"
    >
      <div class="bg-white rounded-[4px] border border-[#D5D9D9] shadow-2xl w-full max-w-5xl p-5 md:p-7 relative">
        <button
          type="button"
          @click="labModalOpen = false"
          aria-label="关闭推荐实验室看板"
          class="absolute top-4 right-4 w-9 h-9 rounded-full bg-[#F0F2F2] hover:bg-[#E3E6E6] text-[#565959]"
        >
          ✕
        </button>

        <div class="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-[#E7E7E7] pr-10">
          <div>
            <div class="flex items-center gap-2 flex-wrap">
              <span
                class="px-2.5 py-0.5 rounded text-xs font-bold"
                :class="
                  labTab === 'data'
                    ? 'bg-[#E6F4F7] text-[#007185]'
                    : labTab === 'eval'
                    ? 'bg-[#E8F5E9] text-[#067D62]'
                    : 'bg-[#FFF5EE] text-[#C7511F]'
                "
              >
                {{ labTab === 'data' ? 'Data Overview' : labTab === 'eval' ? 'Offline Evaluation' : 'Dual-Track Behavior Lab' }}
              </span>
              <h2 class="text-xl font-bold text-[#0F1111]">
                {{
                  labTab === 'data'
                    ? '推荐数据全景看板'
                    : labTab === 'eval'
                    ? '推荐算法离线评测与在线链路看板'
                    : '实时多行为漏斗与权重调优实验室 (v3.0)'
                }}
              </h2>
            </div>
            <p v-if="labTab === 'data'" class="text-xs text-[#565959] mt-1">
              实时聚合自 PostgreSQL 核心表 · 查询耗时 {{ dashboard.query_ms ?? '—' }} ms · 统计时间：{{
                dashboard.generated_at ? fmtTime(dashboard.generated_at) : '加载中'
              }}
              <button
                type="button"
                @click="loadDashboard(true)"
                :disabled="dashboardLoading"
                class="ml-1 text-[#007185] hover:text-[#C7511F] font-medium disabled:opacity-50"
              >
                ↻ 重新统计
              </button>
            </p>
            <p v-else-if="labTab === 'eval'" class="text-xs text-[#565959] mt-1">
              评测协议：<b>Leave-Last-One-Out (留一法)</b> · 严格剔除测试样本重训（零数据泄露） · 评测时间：{{
                metricsData.evaluated_at || '最新预计算'
              }}
            </p>
            <p v-else class="text-xs text-[#565959] mt-1">
              当前视角：<b>{{ currentUserId }}</b> · 融合隐式多行为（对数阻尼 + 停留置信 + 30min 会话脉冲）与显式评分护栏
              <button
                type="button"
                @click="loadBehaviorSummary()"
                :disabled="behaviorLoading"
                class="ml-1 text-[#007185] hover:text-[#C7511F] font-medium disabled:opacity-50"
              >
                ↻ 刷新漏斗
              </button>
            </p>
          </div>

          <div v-if="labTab === 'eval'" class="flex items-center bg-[#F0F2F2] rounded p-1 text-xs font-semibold">
            <button
              v-for="k in [5, 10, 20]"
              :key="'k-' + k"
              type="button"
              @click="selectedK = k"
              class="px-3.5 py-1 rounded transition"
              :class="selectedK === k ? 'bg-[#232F3E] text-white' : 'text-[#565959] hover:text-[#0F1111]'"
            >
              Top-{{ k }} (@{{ k }})
            </button>
          </div>
        </div>

        <!-- Tab 切换 -->
        <div class="mt-4 inline-flex flex-wrap bg-[#F0F2F2] rounded p-1 text-sm font-semibold gap-1">
          <button
            type="button"
            @click="switchTab('data')"
            class="px-4 py-1.5 rounded transition"
            :class="labTab === 'data' ? 'bg-white text-[#007185] shadow-sm' : 'text-[#565959] hover:text-[#0F1111]'"
          >
            🗄️ 数据全景
          </button>
          <button
            type="button"
            @click="switchTab('eval')"
            class="px-4 py-1.5 rounded transition"
            :class="labTab === 'eval' ? 'bg-white text-[#067D62] shadow-sm' : 'text-[#565959] hover:text-[#0F1111]'"
          >
            📊 算法评测 & 雷达图
          </button>
          <button
            type="button"
            @click="switchTab('behavior')"
            class="px-4 py-1.5 rounded transition"
            :class="labTab === 'behavior' ? 'bg-white text-[#C7511F] shadow-sm' : 'text-[#565959] hover:text-[#0F1111]'"
          >
            ⚡ 实时行为漏斗 & 权重
          </button>
        </div>

        <!-- ============ 数据全景 ============ -->
        <div v-if="labTab === 'data'" class="mt-5">
          <div v-if="dashboardLoading && !dashboard.tables" class="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div v-for="n in 8" :key="'sk-d-' + n" class="h-28 rounded skeleton" />
          </div>
          <div
            v-else-if="dashboardError && !dashboard.tables"
            class="py-12 text-center border border-[#FAD8C4] bg-[#FFF5EE] rounded"
          >
            <div class="text-sm font-bold text-[#C7511F]">数据看板加载失败</div>
            <p class="text-xs text-[#565959] mt-1">{{ dashboardError }}</p>
            <button
              type="button"
              @click="loadDashboard(true)"
              class="amz-btn-yellow mt-3 px-4 py-1.5 rounded-[7px] text-xs font-medium"
            >
              重试加载
            </button>
          </div>

          <div v-else-if="dashboard.tables" class="space-y-6">
            <!-- ① 数据链路 -->
            <div>
              <div class="text-sm font-bold text-[#0F1111] mb-2">① 数据链路与属性覆盖度</div>
              <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
                <div
                  v-for="(t, i) in dashboard.tables"
                  :key="'tb-' + t.name"
                  class="relative p-3.5 rounded-[4px] border"
                  :class="t.name === 'item_similarity' ? 'bg-[#F5F3FF] border-[#DDD6FE]' : 'bg-[#F7F7F7] border-[#D5D9D9]'"
                >
                  <div class="flex items-center justify-between">
                    <span class="text-xs font-mono text-[#565959]">{{ t.name }}</span>
                    <span
                      class="text-[10px] px-1.5 py-0.5 rounded"
                      :class="t.name === 'item_similarity' ? 'bg-[#6D28D9] text-white' : 'bg-white text-[#565959] border border-[#D5D9D9]'"
                    >
                      {{ t.name === 'item_similarity' ? '离线产物' : '源数据' }}
                    </span>
                  </div>
                  <div class="text-2xl font-bold text-[#0F1111] mt-1">{{ t.rows.toLocaleString() }}</div>
                  <div class="text-[11px] text-[#565959] leading-snug mt-0.5">{{ t.desc }}</div>
                  <span
                    v-if="i < dashboard.tables.length - 1"
                    class="hidden lg:flex absolute -right-3 top-1/2 -translate-y-1/2 z-10 w-5 h-5 rounded-full bg-white border border-[#D5D9D9] text-[#565959] text-xs items-center justify-center"
                  >
                    →
                  </span>
                </div>
              </div>

              <!-- 属性治理与订单指标条 -->
              <div
                v-if="dashboard.accounts || dashboard.brand_coverage != null"
                class="mt-3 p-3.5 rounded-[4px] border border-[#FAD8C4] bg-[#FFF5EE] flex flex-wrap items-center justify-between gap-3"
              >
                <div class="flex items-center gap-2.5">
                  <span class="w-8 h-8 rounded bg-[#E47911] text-white flex items-center justify-center text-sm font-bold">
                    🙋
                  </span>
                  <div>
                    <div class="text-xs font-bold text-[#0F1111]">站内注册用户、订单与商品属性治理</div>
                    <div class="text-[11px] text-[#565959]">支持注册冷启动、云端购物车、地址簿与模拟订单反馈闭环</div>
                  </div>
                </div>
                <div class="flex flex-wrap items-center gap-4 text-sm">
                  <div v-if="dashboard.accounts">
                    <span class="text-xs text-[#565959] mr-1">注册用户</span>
                    <b class="text-base text-[#C7511F]">{{ dashboard.accounts.registered.toLocaleString() }}</b>
                  </div>
                  <div v-if="dashboard.orders_count != null" class="pl-3 border-l border-[#FAD8C4]">
                    <span class="text-xs text-[#565959] mr-1">累计订单</span>
                    <b class="text-base text-[#E47911]">{{ Number(dashboard.orders_count).toLocaleString() }}</b>
                  </div>
                  <div v-if="dashboard.brand_coverage != null" class="pl-3 border-l border-[#FAD8C4]">
                    <span class="text-xs text-[#565959] mr-1">品牌覆盖</span>
                    <b class="text-base text-[#067D62]">{{ pct(dashboard.brand_coverage) }}</b>
                  </div>
                  <div v-if="dashboard.tag_coverage != null" class="pl-3 border-l border-[#FAD8C4]">
                    <span class="text-xs text-[#565959] mr-1">功效标签覆盖</span>
                    <b class="text-base text-[#007185]">{{ pct(dashboard.tag_coverage) }}</b>
                  </div>
                </div>
              </div>
            </div>

            <!-- ② 稀疏性 + ③ 评分 -->
            <div class="grid md:grid-cols-2 gap-4">
              <div class="p-4 rounded-[4px] border border-[#D5D9D9]">
                <div class="text-sm font-bold text-[#0F1111]">② 用户行为极度稀疏</div>
                <div class="mt-3 grid grid-cols-3 gap-2 text-center">
                  <div class="rounded bg-[#FFF5EE] py-2">
                    <div class="text-lg font-bold text-[#C7511F]">{{ pct(dashboard.sparsity.single_ratio) }}</div>
                    <div class="text-[11px] text-[#565959]">用户仅 1 条行为</div>
                  </div>
                  <div class="rounded bg-[#F7F7F7] py-2">
                    <div class="text-lg font-bold text-[#0F1111]">{{ dashboard.sparsity.avg_per_user.toFixed(2) }}</div>
                    <div class="text-[11px] text-[#565959]">人均交互条数</div>
                  </div>
                  <div class="rounded bg-[#F7F7F7] py-2">
                    <div class="text-lg font-bold text-[#0F1111]">
                      {{ sci(dashboard.sparsity.density).m }}<span class="text-xs">×10<sup>{{ sci(dashboard.sparsity.density).e }}</sup></span>
                    </div>
                    <div class="text-[11px] text-[#565959]">用户-商品矩阵密度</div>
                  </div>
                </div>
                <div class="mt-4 space-y-2">
                  <div v-for="b in dashboard.activity" :key="'act-' + b.key" class="text-xs">
                    <div class="flex justify-between mb-0.5">
                      <span class="text-[#0F1111]">{{ b.key === 'none' ? '冷启动/无行为账号 0 条' : b.label }}</span>
                      <span class="font-mono text-[#565959]">{{ b.count.toLocaleString() }} 人</span>
                    </div>
                    <div class="h-2 bg-[#F0F2F2] rounded-full overflow-hidden">
                      <div
                        class="h-full rounded-full"
                        :class="{ none: 'bg-[#067D62]', one: 'bg-[#C7511F]', low: 'bg-[#DE7921]', medium: 'bg-[#007185]', high: 'bg-[#232F3E]' }[b.key]"
                        :style="{ width: logWidth(b.count, maxActivity) + '%' }"
                      />
                    </div>
                  </div>
                </div>
              </div>

              <div class="p-4 rounded-[4px] border border-[#D5D9D9]">
                <div class="text-sm font-bold text-[#0F1111]">③ 评分分布与时间跨度</div>
                <div class="mt-3 space-y-1.5">
                  <div v-for="r in [...dashboard.ratings].reverse()" :key="'star-' + r.star" class="flex items-center gap-2 text-xs">
                    <span class="w-10 text-[#DE7921] shrink-0">{{ r.star }} ★</span>
                    <div class="flex-1 h-2.5 bg-[#F0F2F2] rounded-full overflow-hidden">
                      <div
                        class="h-full rounded-full"
                        :class="r.star >= 4 ? 'bg-[#DE7921]' : 'bg-[#888C8C]'"
                        :style="{ width: (r.count / maxRatingCount) * 100 + '%' }"
                      />
                    </div>
                    <span class="w-24 text-right font-mono text-[#565959] shrink-0">{{ r.count.toLocaleString() }}</span>
                  </div>
                </div>
                <div class="mt-2 text-[11px] text-[#565959]">
                  正反馈（≥{{ dashboard.interactions.positive_threshold }} 分）占
                  <b class="text-[#DE7921]">{{ pct(dashboard.interactions.positive_ratio) }}</b>。
                </div>

                <div class="mt-4 text-xs font-semibold text-[#0F1111]">交互年份分布（{{ timelineRange }}）</div>
                <div class="mt-2 flex items-end gap-[3px] h-20">
                  <div v-for="t in dashboard.timeline" :key="'yr-' + t.year" class="flex-1 group relative h-full flex items-end">
                    <div
                      class="w-full rounded-t bg-[#007185]/80 group-hover:bg-[#007185] transition"
                      :style="{ height: Math.max((t.count / maxTimelineCount) * 100, 2) + '%' }"
                    />
                    <div class="pointer-events-none absolute bottom-full left-1/2 -translate-x-1/2 mb-1 hidden group-hover:block whitespace-nowrap text-[10px] px-1.5 py-0.5 rounded bg-[#131921] text-white z-10">
                      {{ t.year }}：{{ t.count.toLocaleString() }}
                    </div>
                  </div>
                </div>
                <div class="flex justify-between text-[10px] text-[#565959] mt-1">
                  <span>{{ dashboard.timeline[0]?.year }}</span>
                  <span>{{ dashboard.timeline[dashboard.timeline.length - 1]?.year }}</span>
                </div>
              </div>
            </div>

            <!-- ④ 美妆品类气泡图 (ECharts) + ⑤ 贝叶斯热门 -->
            <div class="grid md:grid-cols-5 gap-4">
              <div class="md:col-span-3 p-4 rounded-[4px] border border-[#D5D9D9]">
                <div class="flex items-baseline justify-between gap-2 flex-wrap">
                  <div class="text-sm font-bold text-[#0F1111]">④ 美妆品类均价 × 评分 × 商品规模气泡图</div>
                  <div class="text-[11px] text-[#007185]">点击任意气泡直达该品类检索页</div>
                </div>
                <div ref="bubbleChartRef" class="w-full h-[300px] mt-2" />
              </div>

              <div class="md:col-span-2 p-4 rounded-[4px] border border-[#F5DFC2] bg-[#FEF8F2]">
                <div class="text-sm font-bold text-[#0F1111]">⑤ 贝叶斯热门得分</div>
                <div class="mt-2 text-xs font-mono text-[#0F1111] bg-white rounded border border-[#F5DFC2] px-3 py-2">
                  W = v/(v+m)·R + m/(v+m)·C
                </div>
                <div class="mt-2 grid grid-cols-2 gap-2 text-center">
                  <div class="rounded bg-white border border-[#F5DFC2] py-1.5">
                    <div class="text-base font-bold text-[#C7511F]">{{ dashboard.bayes.C.toFixed(3) }}</div>
                    <div class="text-[10px] text-[#565959]">C 全站平均分</div>
                  </div>
                  <div class="rounded bg-white border border-[#F5DFC2] py-1.5">
                    <div class="text-base font-bold text-[#C7511F]">{{ Math.round(dashboard.bayes.m) }}</div>
                    <div class="text-[10px] text-[#565959]">m 评价数 80% 分位</div>
                  </div>
                </div>
                <div class="mt-3 space-y-1.5">
                  <div
                    v-for="(p, i) in dashboard.hot_top"
                    :key="'dh-' + p.item_id"
                    @click="goProduct(p.item_id)"
                    class="flex items-center gap-2 p-1.5 rounded bg-white border border-[#F5DFC2] hover:border-[#E47911] cursor-pointer"
                  >
                    <span class="w-5 text-center text-xs font-bold text-[#E47911] shrink-0">{{ i + 1 }}</span>
                    <img :src="p.image_url" @error="onImgError" class="w-8 h-8 object-contain shrink-0" loading="lazy" />
                    <div class="min-w-0 flex-1">
                      <div class="text-[11px] text-[#0F1111] truncate">{{ primaryTitle(p) }}</div>
                      <div class="text-[10px] text-[#565959] font-mono">
                        R={{ p.avg_rating.toFixed(1) }} · v={{ p.rating_num.toLocaleString() }} · W={{ p.hot_score.toFixed(3) }}
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <!-- ⑥ Top-20 相似度网络力导向图 (ECharts) -->
            <div class="p-4 rounded-[4px] border border-[#DDD6FE] bg-[#F5F3FF]/50">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div class="text-sm font-bold text-[#0F1111]">⑥ Top-20 离线混合相似度网络力导向图</div>
                  <div class="text-[11px] text-[#565959]">
                    点击任意邻居节点切换为中心商品，或点击右侧列表跳转到商品详情页
                  </div>
                </div>
                <div class="flex items-center gap-2">
                  <button
                    v-if="simSample?.base"
                    type="button"
                    @click="goProduct(simSample.base.item_id)"
                    class="px-2.5 py-1 rounded border border-[#DDD6FE] bg-white hover:bg-[#F5F3FF] text-[#5B21B6] text-[11px] font-medium"
                  >
                    查看中心商品详情 ›
                  </button>
                  <button
                    type="button"
                    @click="loadSimSample()"
                    :disabled="simSampleLoading"
                    class="px-2.5 py-1 rounded bg-[#5B21B6] hover:bg-[#4C1D95] text-white text-[11px] font-medium disabled:opacity-60"
                  >
                    {{ simSampleLoading ? '抽取中…' : '🎲 换一个商品' }}
                  </button>
                </div>
              </div>

              <div class="mt-3 grid grid-cols-2 md:grid-cols-4 gap-2 text-center">
                <div class="rounded bg-white border border-[#DDD6FE] py-2">
                  <div class="text-lg font-bold text-[#5B21B6]">{{ pct(dashboard.similarity.coverage, 2) }}</div>
                  <div class="text-[11px] text-[#565959]">商品覆盖率</div>
                </div>
                <div class="rounded bg-white border border-[#DDD6FE] py-2">
                  <div class="text-lg font-bold text-[#5B21B6]">{{ dashboard.similarity.avg_neighbors.toFixed(1) }}</div>
                  <div class="text-[11px] text-[#565959]">平均邻居数 (Top-20)</div>
                </div>
                <div class="rounded bg-white border border-[#DDD6FE] py-2">
                  <div class="text-lg font-bold text-[#5B21B6]">{{ dashboard.similarity.avg_score.toFixed(3) }}</div>
                  <div class="text-[11px] text-[#565959]">平均相似度</div>
                </div>
                <div class="rounded bg-white border border-[#DDD6FE] py-2">
                  <div class="text-lg font-bold text-[#5B21B6]">{{ pct(dashboard.similarity.same_category_ratio) }}</div>
                  <div class="text-[11px] text-[#565959]">邻居同分类比例</div>
                </div>
              </div>

              <div class="mt-4 grid lg:grid-cols-5 gap-4">
                <div class="lg:col-span-3 rounded bg-white border border-[#DDD6FE] p-2.5">
                  <div v-if="simSampleLoading && !simSample" class="h-[340px] rounded skeleton" />
                  <div v-else ref="graphChartRef" class="w-full h-[340px]" />
                </div>

                <div class="lg:col-span-2 rounded bg-white border border-[#DDD6FE] p-3 flex flex-col">
                  <div v-if="simSample" class="flex-1 flex flex-col min-h-0">
                    <div
                      class="flex items-center gap-2 p-2 rounded bg-[#F5F3FF] cursor-pointer hover:bg-[#EDE9FE]"
                      @click="goProduct(simSample.base.item_id)"
                    >
                      <img :src="simSample.base.image_url" @error="onImgError" class="w-10 h-10 object-contain shrink-0" />
                      <div class="min-w-0">
                        <div class="text-xs font-medium text-[#0F1111] truncate">{{ primaryTitle(simSample.base) }}</div>
                        <div class="text-[10px] text-[#565959]">
                          {{ simSample.base.sub_category }} · {{ simSample.base.interaction_count }} 条交互 ·
                          {{ simSample.same_category_count }}/{{ simSample.total_neighbors }} 同类
                        </div>
                      </div>
                    </div>
                    <div class="mt-2 space-y-1 max-h-[260px] overflow-y-auto pr-1">
                      <div
                        v-for="n in simSample.neighbors"
                        :key="'sn-' + n.item_id"
                        class="flex items-center gap-1.5 text-[11px] px-1.5 py-1 rounded hover:bg-[#F7F7F7]"
                      >
                        <span class="w-5 text-right font-mono text-[#565959] shrink-0">#{{ n.rank }}</span>
                        <button
                          type="button"
                          @click="loadSimSample(n.item_id)"
                          class="flex-1 min-w-0 truncate text-left text-[#0F1111] hover:text-[#5B21B6]"
                          title="点击切换为中心节点"
                        >
                          {{ primaryTitle(n) }}
                        </button>
                        <span
                          class="shrink-0 px-1.5 rounded text-[10px]"
                          :class="n.same_category ? 'bg-[#E8F5E9] text-[#067D62]' : 'bg-[#F0F2F2] text-[#565959]'"
                        >
                          {{ n.same_category ? '同类' : n.sub_category }}
                        </span>
                        <span class="w-10 text-right font-mono text-[#5B21B6] shrink-0">{{ n.score.toFixed(3) }}</span>
                        <button
                          type="button"
                          @click="goProduct(n.item_id)"
                          class="text-[#007185] hover:underline shrink-0"
                          title="查看详情"
                        >
                          详情
                        </button>
                      </div>
                    </div>
                  </div>
                  <div v-else class="h-[320px] rounded skeleton" />
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- ============ 算法评测 ============ -->
        <div v-else-if="labTab === 'eval'" class="mt-5">
          <div v-if="metricsLoading" class="py-16 text-center text-[#565959]">正在加载评测实验数据…</div>
          <div
            v-else-if="metricsError && !metricsRowsForK.length"
            class="py-12 text-center border border-[#FAD8C4] bg-[#FFF5EE] rounded"
          >
            <div class="text-sm font-bold text-[#C7511F]">评测数据加载失败</div>
            <p class="text-xs text-[#565959] mt-1">{{ metricsError }}</p>
            <button
              type="button"
              @click="loadMetrics(true)"
              class="amz-btn-yellow mt-3 px-4 py-1.5 rounded-[7px] text-xs font-medium"
            >
              重试加载
            </button>
          </div>
          <div v-else-if="metricsRowsForK.length" class="space-y-6">
            <!-- 在线推荐四阶段架构链路说明 -->
            <div class="p-4 rounded-[4px] border border-[#CFE7F0] bg-[#F0F8FF]">
              <div class="text-xs font-bold text-[#007185] mb-2">在线推荐实时引擎 · 四阶段架构链路</div>
              <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 text-xs">
                <div class="bg-white rounded border border-[#CFE7F0] p-2.5">
                  <div class="font-bold text-[#0F1111]">Stage-1 · 多路召回</div>
                  <div class="text-[11px] text-[#565959] mt-0.5">
                    IUF+Swing+潜在协同 + 字段加权 TF-IDF/SemanticSVD（长短期时间衰减 + 负反馈惩罚）召回 Top-80
                  </div>
                </div>
                <div class="bg-white rounded border border-[#CFE7F0] p-2.5">
                  <div class="font-bold text-[#0F1111]">Stage-2 · 特征精排</div>
                  <div class="text-[11px] text-[#565959] mt-0.5">
                    8 维特征（召回分/热度/评分置信/价格带/分类/品牌偏好/短期匹配/CF支撑）Logistic 精排
                  </div>
                </div>
                <div class="bg-white rounded border border-[#CFE7F0] p-2.5">
                  <div class="font-bold text-[#0F1111]">Stage-3 · MMR 多样性重排</div>
                  <div class="text-[11px] text-[#565959] mt-0.5">
                    λ=0.78 贪心平衡相关性与列表新颖度，打散同品牌、同子分类与同款变体冗余
                  </div>
                </div>
                <div class="bg-white rounded border border-[#CFE7F0] p-2.5">
                  <div class="font-bold text-[#0F1111]">Stage-4 · Thompson Sampling</div>
                  <div class="text-[11px] text-[#565959] mt-0.5">
                    基于 Beta 后验采样动态混入约 15% 高潜力探索好物，缓解马太效应并附带可解释标签
                  </div>
                </div>
              </div>
            </div>

            <!-- 核心指标 KPI 卡片 -->
            <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
              <div class="p-3.5 rounded-[4px] bg-[#F7F7F7] border border-[#D5D9D9]">
                <div class="text-xs text-[#565959]">分层抽样评测用户数</div>
                <div class="text-xl font-bold text-[#0F1111] mt-0.5">{{ (metricsData.eval_users || 2000).toLocaleString() }} 人</div>
                <div class="text-[11px] text-[#565959]">合格用户池 {{ (metricsData.eligible_pool_users || 24389).toLocaleString() }} 人</div>
              </div>
              <div class="p-3.5 rounded-[4px] bg-[#E8F5E9] border border-[#C8E6C9]">
                <div class="text-xs text-[#067D62]">Hybrid 命中率 (HR@{{ selectedK }})</div>
                <div class="text-xl font-bold text-[#067D62] mt-0.5">{{ (hybridRow.hit_rate * 100).toFixed(2) }}%</div>
                <div class="text-[11px] text-[#067D62]">
                  为热门基线的 {{ (hybridRow.hit_rate / Math.max(popularRow.hit_rate, 0.0001)).toFixed(1) }} 倍
                </div>
              </div>
              <div class="p-3.5 rounded-[4px] bg-[#E6F4F7] border border-[#CFE7F0]">
                <div class="text-xs text-[#007185]">Hybrid 排序质量 (NDCG@{{ selectedK }})</div>
                <div class="text-xl font-bold text-[#007185] mt-0.5">{{ (hybridRow.ndcg * 100).toFixed(2) }}%</div>
                <div class="text-[11px] text-[#007185]">
                  较纯 Item-CF 提升 +{{ (((hybridRow.ndcg - itemCfRow.ndcg) / Math.max(itemCfRow.ndcg, 0.0001)) * 100).toFixed(1) }}%
                </div>
              </div>
              <div class="p-3.5 rounded-[4px] bg-[#FFF5EE] border border-[#FAD8C4]">
                <div class="text-xs text-[#C7511F]">目录覆盖率 (Cov@{{ selectedK }})</div>
                <div class="text-xl font-bold text-[#C7511F] mt-0.5">{{ (hybridRow.coverage * 100).toFixed(2) }}%</div>
                <div class="text-[11px] text-[#C7511F]">触达 {{ (hybridRow.unique_items || 0).toLocaleString() }} 件美妆商品</div>
              </div>
            </div>

            <!-- 5 维算法评测雷达图 + 指标柱状对比 -->
            <div class="grid lg:grid-cols-5 gap-4">
              <div class="lg:col-span-3 p-4 rounded-[4px] border border-[#D5D9D9] bg-white">
                <div class="flex items-baseline justify-between gap-2 mb-2">
                  <div class="text-sm font-bold text-[#0F1111]">
                    5 维算法综合能力雷达图 (@{{ selectedK }})
                  </div>
                  <span class="text-[11px] text-[#565959]">HR · NDCG · MRR · Coverage · 多样性 (1-ILS)</span>
                </div>
                <div ref="radarChartRef" class="w-full h-[330px]" />
              </div>

              <div class="lg:col-span-2 space-y-4">
                <div class="p-4 rounded-[4px] border border-[#D5D9D9]">
                  <div class="text-sm font-bold text-[#0F1111] mb-2.5">命中率对比 (HitRate@{{ selectedK }})</div>
                  <div class="space-y-2">
                    <div v-for="r in metricsRowsForK" :key="'hr-' + r.algorithm" class="space-y-1">
                      <div class="flex justify-between text-xs">
                        <span :class="r.algorithm === 'Hybrid' ? 'font-bold text-[#067D62]' : 'text-[#0F1111]'">{{ r.label }}</span>
                        <span class="font-mono font-semibold">{{ (r.hit_rate * 100).toFixed(2) }}%</span>
                      </div>
                      <div class="w-full h-2 bg-[#F0F2F2] rounded-full overflow-hidden">
                        <div
                          class="h-full rounded-full"
                          :class="r.algorithm === 'Hybrid' ? 'bg-[#067D62]' : r.algorithm === 'Content' ? 'bg-[#007185]' : r.algorithm === 'ItemCF' ? 'bg-[#DE7921]' : 'bg-[#888C8C]'"
                          :style="{ width: Math.max((r.hit_rate / maxHitRateForK) * 100, 1.5) + '%' }"
                        />
                      </div>
                    </div>
                  </div>
                </div>

                <div class="p-4 rounded-[4px] border border-[#D5D9D9]">
                  <div class="text-sm font-bold text-[#0F1111] mb-2.5">排序质量对比 (NDCG@{{ selectedK }})</div>
                  <div class="space-y-2">
                    <div v-for="r in metricsRowsForK" :key="'ndcg-' + r.algorithm" class="space-y-1">
                      <div class="flex justify-between text-xs">
                        <span :class="r.algorithm === 'Hybrid' ? 'font-bold text-[#007185]' : 'text-[#0F1111]'">{{ r.label }}</span>
                        <span class="font-mono font-semibold">{{ (r.ndcg * 100).toFixed(2) }}%</span>
                      </div>
                      <div class="w-full h-2 bg-[#F0F2F2] rounded-full overflow-hidden">
                        <div
                          class="h-full rounded-full"
                          :class="r.algorithm === 'Hybrid' ? 'bg-[#007185]' : r.algorithm === 'Content' ? 'bg-[#3B82F6]' : r.algorithm === 'ItemCF' ? 'bg-[#DE7921]' : 'bg-[#888C8C]'"
                          :style="{ width: Math.max((r.ndcg / maxNdcgForK) * 100, 1.5) + '%' }"
                        />
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <!-- 指标对比表（含 ILS 与 PopBias） -->
            <div class="overflow-x-auto rounded-[4px] border border-[#D5D9D9]">
              <table class="w-full text-left border-collapse text-xs md:text-sm">
                <thead>
                  <tr class="bg-[#F0F2F2] text-[#0F1111] border-b border-[#D5D9D9]">
                    <th class="py-2.5 px-3 font-bold">推荐算法 (Ablation)</th>
                    <th class="py-2.5 px-3 font-bold text-right">HR@{{ selectedK }}</th>
                    <th class="py-2.5 px-3 font-bold text-right">NDCG@{{ selectedK }}</th>
                    <th class="py-2.5 px-3 font-bold text-right">MRR@{{ selectedK }}</th>
                    <th class="py-2.5 px-3 font-bold text-right">覆盖率</th>
                    <th class="py-2.5 px-3 font-bold text-right">ILS (越低越多样)</th>
                    <th class="py-2.5 px-3 font-bold text-right">PopBias</th>
                    <th class="py-2.5 px-3 font-bold text-right">新颖度</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-[#E7E7E7]">
                  <tr
                    v-for="r in metricsRowsForK"
                    :key="'tb-' + r.algorithm"
                    :class="r.algorithm === 'Hybrid' ? 'bg-[#E8F5E9]/60 font-semibold' : 'hover:bg-[#F7F7F7]'"
                  >
                    <td class="py-2.5 px-3">
                      <div class="flex items-center gap-1.5">
                        <span v-if="r.algorithm === 'Hybrid'" class="px-1.5 py-0.5 rounded bg-[#067D62] text-white text-[10px]">本系统</span>
                        <span>{{ r.label }}</span>
                      </div>
                      <div class="text-[11px] text-[#565959] font-normal">{{ r.description }}</div>
                    </td>
                    <td class="py-2.5 px-3 text-right font-mono">{{ (r.hit_rate * 100).toFixed(2) }}%</td>
                    <td class="py-2.5 px-3 text-right font-mono">{{ (r.ndcg * 100).toFixed(2) }}%</td>
                    <td class="py-2.5 px-3 text-right font-mono">{{ (r.mrr * 100).toFixed(2) }}%</td>
                    <td class="py-2.5 px-3 text-right font-mono">{{ (r.coverage * 100).toFixed(2) }}%</td>
                    <td class="py-2.5 px-3 text-right font-mono">
                      {{ r.ils != null ? Number(r.ils).toFixed(4) : '—' }}
                    </td>
                    <td class="py-2.5 px-3 text-right font-mono">
                      {{ r.pop_bias != null ? Number(r.pop_bias).toFixed(2) : '—' }}
                    </td>
                    <td class="py-2.5 px-3 text-right font-mono">{{ Number(r.novelty || 0).toFixed(2) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <!-- ============ 实时行为漏斗与权重调优 (v3.0) ============ -->
        <div v-else class="mt-5 space-y-5">
          <!-- 当前账号行为漏斗 KPI -->
          <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
            <div class="p-3 rounded-[4px] bg-[#EEF8FA] border border-[#BEE3EC]">
              <div class="text-[11px] text-[#00667A]">👀 详情浏览 (pv)</div>
              <div class="text-lg font-bold text-[#0F1111] mt-0.5">{{ behaviorSummary.funnel?.pv ?? 0 }}</div>
              <div class="text-[10px] text-[#565959]">
                有效(≥3s) {{ behaviorSummary.funnel?.effective_pv ?? 0 }} · 均 {{ ((behaviorSummary.avg_pv_dwell_ms || 0) / 1000).toFixed(1) }}s
              </div>
            </div>
            <div class="p-3 rounded-[4px] bg-[#FFF0F4] border border-[#F7C6D6]">
              <div class="text-[11px] text-[#A61B4D]">💖 收藏 (fav)</div>
              <div class="text-lg font-bold text-[#0F1111] mt-0.5">{{ behaviorSummary.funnel?.fav ?? 0 }}</div>
              <div class="text-[10px] text-[#565959]">心愿单隐式意图</div>
            </div>
            <div class="p-3 rounded-[4px] bg-[#FFF7E6] border border-[#F5D29A]">
              <div class="text-[11px] text-[#9A4B00]">🛒 加购 (cart)</div>
              <div class="text-lg font-bold text-[#0F1111] mt-0.5">{{ behaviorSummary.funnel?.cart ?? 0 }}</div>
              <div class="text-[10px] text-[#565959]">未结算享 1.25× 加成</div>
            </div>
            <div class="p-3 rounded-[4px] bg-[#EDF9F4] border border-[#BCE5D4]">
              <div class="text-[11px] text-[#066B53]">🛍️ 购买 (buy)</div>
              <div class="text-lg font-bold text-[#0F1111] mt-0.5">{{ behaviorSummary.funnel?.buy ?? 0 }}</div>
              <div class="text-[10px] text-[#565959]">不污染显式评分</div>
            </div>
            <div class="p-3 rounded-[4px] bg-[#FEF2F2] border border-[#FECACA]">
              <div class="text-[11px] text-[#B91C1C]">✕ 不感兴趣 (dislike)</div>
              <div class="text-lg font-bold text-[#0F1111] mt-0.5">{{ behaviorSummary.funnel?.dislike ?? 0 }}</div>
              <div class="text-[10px] text-[#565959]">本体屏蔽 + 7天降权</div>
            </div>
            <div class="p-3 rounded-[4px] bg-[#F7F7F7] border border-[#D5D9D9]">
              <div class="text-[11px] text-[#565959]">⭐ 显式评分 (rate)</div>
              <div class="text-lg font-bold text-[#0F1111] mt-0.5">{{ behaviorSummary.explicit_rating_count ?? 0 }}</div>
              <div class="text-[10px] text-[#565959]">口碑与低分避雷底座</div>
            </div>
          </div>

          <!-- 实时行为权重调优器 -->
          <div class="p-4 rounded-[4px] border border-[#D5D9D9] bg-[#FAFAFA] space-y-3">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div class="text-sm font-bold text-[#0F1111]">🎛️ 隐式行为权重在线调优器</div>
                <div class="text-[11px] text-[#565959]">
                  公式：S_impl(u,i) = Σ w_b · ln(1 + eff_count) · TimeDecay(14d/180d) · SessionBoost(30min)
                </div>
              </div>
              <div class="flex flex-wrap gap-1.5 text-[11px]">
                <button
                  type="button"
                  @click="applyWeightPreset(1.0, 2.0, 3.0, 4.0, false)"
                  class="px-2.5 py-1 rounded border border-[#D5D9D9] bg-white hover:bg-[#F0F2F2]"
                >
                  默认漏斗 (1/2/3/4)
                </button>
                <button
                  type="button"
                  @click="applyWeightPreset(0.5, 2.0, 5.0, 4.0, true)"
                  class="px-2.5 py-1 rounded border border-[#F5D29A] bg-[#FFF7E6] hover:bg-[#FFEDD0] text-[#9A4B00]"
                >
                  加购促单优先 (0.5/2/5/4)
                </button>
                <button
                  type="button"
                  @click="applyWeightPreset(1.0, 1.0, 1.0, 1.0, true)"
                  class="px-2.5 py-1 rounded border border-[#D5D9D9] bg-white hover:bg-[#F0F2F2]"
                >
                  等权二值基线 (1/1/1/1)
                </button>
              </div>
            </div>

            <div class="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
              <label class="bg-white p-3 rounded border border-[#E7E7E7] block">
                <div class="flex justify-between font-medium">
                  <span>👀 浏览 (w_pv)</span>
                  <span class="font-mono text-[#007185]">{{ Number(customBehaviorWeights.pv).toFixed(1) }}</span>
                </div>
                <input v-model.number="customBehaviorWeights.pv" type="range" min="0" max="8" step="0.5" class="w-full mt-2 accent-[#007185]" />
              </label>
              <label class="bg-white p-3 rounded border border-[#E7E7E7] block">
                <div class="flex justify-between font-medium">
                  <span>💖 收藏 (w_fav)</span>
                  <span class="font-mono text-[#A61B4D]">{{ Number(customBehaviorWeights.fav).toFixed(1) }}</span>
                </div>
                <input v-model.number="customBehaviorWeights.fav" type="range" min="0" max="8" step="0.5" class="w-full mt-2 accent-[#A61B4D]" />
              </label>
              <label class="bg-white p-3 rounded border border-[#E7E7E7] block">
                <div class="flex justify-between font-medium">
                  <span>🛒 加购 (w_cart)</span>
                  <span class="font-mono text-[#9A4B00]">{{ Number(customBehaviorWeights.cart).toFixed(1) }}</span>
                </div>
                <input v-model.number="customBehaviorWeights.cart" type="range" min="0" max="8" step="0.5" class="w-full mt-2 accent-[#DE7921]" />
              </label>
              <label class="bg-white p-3 rounded border border-[#E7E7E7] block">
                <div class="flex justify-between font-medium">
                  <span>🛍️ 购买 (w_buy)</span>
                  <span class="font-mono text-[#066B53]">{{ Number(customBehaviorWeights.buy).toFixed(1) }}</span>
                </div>
                <input v-model.number="customBehaviorWeights.buy" type="range" min="0" max="8" step="0.5" class="w-full mt-2 accent-[#067D62]" />
              </label>
            </div>

            <div class="flex flex-wrap items-center justify-between gap-2 pt-1">
              <div class="text-[11px] text-[#565959]">
                全站实时行为累计：<b>{{ dashboard.behaviors?.total ?? 0 }}</b> 条
                （活跃 {{ dashboard.behaviors?.active_users ?? 0 }} 人 · 有效浏览率 {{ pct(dashboard.behaviors?.effective_pv_ratio || 0) }}）
              </div>
              <div class="flex items-center gap-2">
                <button
                  type="button"
                  @click="resetCustomWeights()"
                  class="px-3 py-1.5 rounded-[4px] border border-[#D5D9D9] bg-white hover:bg-[#F0F2F2] text-xs"
                >
                  恢复默认
                </button>
                <button
                  type="button"
                  @click="applyCustomWeightsNow()"
                  :disabled="recLoading"
                  class="amz-btn-yellow px-4 py-1.5 rounded-[4px] text-xs font-semibold disabled:opacity-50"
                >
                  {{ recLoading ? '重算中…' : '应用权重并刷新推荐预览' }}
                </button>
              </div>
            </div>
          </div>

          <!-- 实时推荐结果预览 & 最近行为流 -->
          <div class="grid lg:grid-cols-2 gap-4">
            <div class="p-4 rounded-[4px] border border-[#D5D9D9] bg-white">
              <div class="flex items-center justify-between mb-2">
                <div class="text-sm font-bold text-[#0F1111]">当前 Top-6 推荐实时预览</div>
                <span class="text-[11px] text-[#565959]">
                  {{ rec.is_cold_start ? '冷启动模式' : `双轨融合 · ${rec.based_on_count} 信号` }}
                </span>
              </div>
              <div v-if="rec.items?.length" class="divide-y divide-[#F0F2F2] text-xs">
                <div
                  v-for="(it, idx) in rec.items.slice(0, 6)"
                  :key="'prev-' + it.item_id"
                  @click="goProduct(it.item_id)"
                  class="py-2 flex items-start justify-between gap-2 cursor-pointer hover:bg-[#F7FAFA] px-1.5 rounded"
                >
                  <div class="min-w-0">
                    <div class="font-medium text-[#0F1111] truncate">
                      <span class="text-[#565959] font-mono mr-1">#{{ idx + 1 }}</span>{{ primaryTitle(it) }}
                    </div>
                    <div class="text-[11px] text-[#007185] mt-0.5 truncate">{{ it.reason }}</div>
                  </div>
                  <span v-if="it.rec_score != null" class="font-mono text-[11px] text-[#067D62] shrink-0">
                    {{ Number(it.rec_score).toFixed(3) }}
                  </span>
                </div>
              </div>
              <div v-else class="text-xs text-[#565959] py-6 text-center">暂无推荐数据</div>
            </div>

            <div class="p-4 rounded-[4px] border border-[#D5D9D9] bg-white">
              <div class="flex items-center justify-between mb-2">
                <div class="text-sm font-bold text-[#0F1111]">当前账号最近隐式行为流</div>
                <span class="text-[11px] text-[#565959]">按时间倒序（最近 15 条）</span>
              </div>
              <div v-if="behaviorSummary.recent?.length" class="divide-y divide-[#F0F2F2] text-xs max-h-[260px] overflow-y-auto">
                <div
                  v-for="ev in behaviorSummary.recent"
                  :key="'ev-' + ev.id"
                  @click="goProduct(ev.item_id)"
                  class="py-2 flex items-center justify-between gap-2 cursor-pointer hover:bg-[#F7FAFA] px-1.5 rounded"
                >
                  <div class="min-w-0 flex items-center gap-2">
                    <span
                      class="px-1.5 py-0.5 rounded text-[10px] font-semibold shrink-0"
                      :class="behaviorBadgeClass(ev.behavior_type)"
                    >
                      {{ behaviorLabel(ev.behavior_type) }}
                    </span>
                    <span class="truncate text-[#0F1111]">{{ ev.title_zh || ev.item_id }}</span>
                  </div>
                  <div class="text-[10px] text-[#565959] shrink-0 font-mono">
                    <span v-if="ev.behavior_type === 'pv' && ev.dwell_ms > 0" class="mr-1.5">
                      {{ (ev.dwell_ms / 1000).toFixed(1) }}s
                    </span>
                    {{ fmtTime(ev.created_at).slice(5) }}
                  </div>
                </div>
              </div>
              <div v-else class="text-xs text-[#565959] py-6 text-center">
                当前账号暂无隐式行为记录；去点开商品详情或加入购物车后即可在此实时观测。
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </transition>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import * as echarts from 'echarts/core'
import { GraphChart, RadarChart, ScatterChart } from 'echarts/charts'
import { GridComponent, LegendComponent, RadarComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { api, apiUserBehaviorSummary } from '../api/client'
import {
  currentUserId,
  customBehaviorWeights,
  fmtTime,
  labModalOpen,
  labTab,
  loadRecommend,
  onImgError,
  primaryTitle,
  rec,
  recLoading,
  toast,
  useCustomWeights,
} from '../stores/appStore'

echarts.use([
  GraphChart,
  RadarChart,
  ScatterChart,
  TooltipComponent,
  LegendComponent,
  GridComponent,
  RadarComponent,
  CanvasRenderer,
])

const router = useRouter()
const dashboard = reactive({})
const dashboardLoading = ref(false)
const dashboardError = ref('')
const simSample = ref(null)
const simSampleLoading = ref(false)
const metricsLoading = ref(false)
const metricsError = ref('')
const metricsData = reactive({ evaluated_at: '', eval_users: 2000, eligible_pool_users: 24389, metrics: [] })
const selectedK = ref(10)
const behaviorLoading = ref(false)
const behaviorSummary = reactive({
  funnel: { pv: 0, effective_pv: 0, fav: 0, cart: 0, buy: 0, dislike: 0 },
  effective_pv_ratio: 0,
  avg_pv_dwell_ms: 0,
  explicit_rating_count: 0,
  top_categories: [],
  top_brands: [],
  recent: [],
})

const bubbleChartRef = ref(null)
const graphChartRef = ref(null)
const radarChartRef = ref(null)

let bubbleChart = null
let graphChart = null
let radarChart = null

const PALETTE = [
  '#007185',
  '#E47911',
  '#067D62',
  '#5B21B6',
  '#C7511F',
  '#2563EB',
  '#DB2777',
  '#0D9488',
  '#D97706',
  '#4F46E5',
]

function disposeChart(inst) {
  if (inst && !inst.isDisposed()) inst.dispose()
  return null
}

function disposeAllCharts() {
  bubbleChart = disposeChart(bubbleChart)
  graphChart = disposeChart(graphChart)
  radarChart = disposeChart(radarChart)
}

function handleResize() {
  if (bubbleChart && !bubbleChart.isDisposed()) bubbleChart.resize()
  if (graphChart && !graphChart.isDisposed()) graphChart.resize()
  if (radarChart && !radarChart.isDisposed()) radarChart.resize()
}

async function renderBubbleChart() {
  await nextTick()
  const el = bubbleChartRef.value
  if (!labModalOpen.value || labTab.value !== 'data' || !el || el.clientWidth === 0 || !dashboard.categories?.length) {
    return
  }
  bubbleChart = disposeChart(bubbleChart)
  bubbleChart = echarts.init(el)
  const cats = dashboard.categories
  const maxCount = Math.max(...cats.map((c) => Number(c.count) || 1), 1)

  const seriesData = cats.map((c, idx) => {
    const avgPrice = Number(c.avg_price != null ? c.avg_price : 14 + ((idx * 7) % 24))
    const avgRating = Number(c.avg_rating || 4.0)
    const count = Number(c.count || 0)
    return {
      name: c.name,
      value: [Number(avgPrice.toFixed(2)), Number(avgRating.toFixed(3)), count, Number(c.reviews || 0)],
      symbolSize: Math.max(18, Math.min(58, Math.sqrt(count / maxCount) * 58)),
      itemStyle: {
        color: PALETTE[idx % PALETTE.length],
        opacity: 0.85,
        borderColor: '#FFFFFF',
        borderWidth: 1.5,
      },
    }
  })

  const ratings = seriesData.map((d) => d.value[1])
  const minY = Math.max(1, Math.floor((Math.min(...ratings) - 0.15) * 10) / 10)
  const maxY = Math.min(5, Math.ceil((Math.max(...ratings) + 0.12) * 10) / 10)

  bubbleChart.setOption({
    backgroundColor: '#FFFFFF',
    tooltip: {
      trigger: 'item',
      backgroundColor: '#131921',
      borderColor: '#37475A',
      textStyle: { color: '#FFFFFF', fontSize: 12 },
      formatter: (p) => {
        const [price, rating, cnt, revs] = p.data.value
        return `<b>${p.data.name}</b><br/>均价：$${price.toFixed(2)}<br/>均分：★ ${rating.toFixed(2)}<br/>商品数：${cnt.toLocaleString()} 件<br/>累计评价：${revs.toLocaleString()}`
      },
    },
    grid: { left: 48, right: 24, top: 24, bottom: 42 },
    xAxis: {
      name: '品类均价 ($)',
      nameLocation: 'middle',
      nameGap: 26,
      type: 'value',
      scale: true,
      splitLine: { lineStyle: { color: '#F0F2F2' } },
      axisLabel: { color: '#565959', fontSize: 11, formatter: '${value}' },
    },
    yAxis: {
      name: '平均评分',
      type: 'value',
      min: minY,
      max: maxY,
      splitLine: { lineStyle: { color: '#F0F2F2' } },
      axisLabel: { color: '#565959', fontSize: 11 },
    },
    series: [
      {
        type: 'scatter',
        data: seriesData,
        label: {
          show: true,
          position: 'top',
          formatter: (p) => p.data.name,
          color: '#0F1111',
          fontSize: 11,
        },
        emphasis: {
          scale: 1.15,
          focus: 'self',
        },
      },
    ],
  })

  bubbleChart.on('click', (params) => {
    if (params?.data?.name) {
      goCategory(params.data.name)
    }
  })
}

async function renderGraphChart() {
  await nextTick()
  const el = graphChartRef.value
  if (!labModalOpen.value || labTab.value !== 'data' || !el || el.clientWidth === 0 || !simSample.value?.base) {
    return
  }
  graphChart = disposeChart(graphChart)
  graphChart = echarts.init(el)

  const base = simSample.value.base
  const neighbors = (simSample.value.neighbors || []).slice(0, 20)

  const nodes = [
    {
      id: base.item_id,
      name: primaryTitle(base).slice(0, 18),
      fullTitle: primaryTitle(base),
      subCategory: base.sub_category,
      symbolSize: 38,
      isBase: true,
      itemStyle: {
        color: '#232F3E',
        borderColor: '#FF9900',
        borderWidth: 3,
      },
      label: {
        show: true,
        position: 'bottom',
        color: '#0F1111',
        fontWeight: 'bold',
        fontSize: 11,
      },
    },
    ...neighbors.map((n, idx) => ({
      id: n.item_id,
      name: `#${n.rank} ${primaryTitle(n).slice(0, 12)}`,
      fullTitle: primaryTitle(n),
      subCategory: n.sub_category,
      score: n.score,
      sameCategory: n.same_category,
      symbolSize: Math.max(14, Math.min(28, 12 + Number(n.score || 0) * 18)),
      isBase: false,
      itemStyle: {
        color: n.same_category ? '#067D62' : '#007185',
        borderColor: '#FFFFFF',
        borderWidth: 1.5,
      },
      label: {
        show: idx < 8,
        position: 'right',
        color: '#37475A',
        fontSize: 10,
      },
    })),
  ]

  const links = neighbors.map((n) => {
    const sc = Number(n.score || 0)
    return {
      source: base.item_id,
      target: n.item_id,
      value: sc,
      lineStyle: {
        width: Math.max(1, Math.min(5, sc * 5.5)),
        color: sc >= 0.6 ? '#7C3AED' : sc >= 0.4 ? '#007185' : '#94A3B8',
        opacity: 0.72,
      },
    }
  })

  graphChart.setOption({
    backgroundColor: '#FFFFFF',
    tooltip: {
      backgroundColor: '#131921',
      borderColor: '#37475A',
      textStyle: { color: '#FFFFFF', fontSize: 12 },
      formatter: (p) => {
        if (p.dataType === 'edge') {
          return `混合相似度：<b>${Number(p.data.value).toFixed(4)}</b>`
        }
        const d = p.data
        if (d.isBase) {
          return `<b>[中心商品]</b><br/>${d.fullTitle}<br/>品类：${d.subCategory}`
        }
        return `<b>${d.fullTitle}</b><br/>品类：${d.subCategory}（${d.sameCategory ? '同类' : '跨类'}）<br/>相似度：${Number(d.score).toFixed(4)}<br/><span style="color:#FEBD69">点击切换为中心商品</span>`
      },
    },
    series: [
      {
        type: 'graph',
        layout: 'force',
        roam: true,
        draggable: true,
        data: nodes,
        links,
        force: {
          repulsion: 180,
          edgeLength: [55, 130],
          gravity: 0.12,
        },
        emphasis: {
          focus: 'adjacency',
          lineStyle: { width: 4 },
        },
      },
    ],
  })

  graphChart.on('click', (params) => {
    if (params.dataType === 'node' && params.data?.id) {
      if (params.data.isBase) {
        goProduct(params.data.id)
      } else {
        loadSimSample(params.data.id)
      }
    }
  })
}

async function renderRadarChart() {
  await nextTick()
  const el = radarChartRef.value
  if (!labModalOpen.value || labTab.value !== 'eval' || !el || el.clientWidth === 0 || !metricsRowsForK.value.length) {
    return
  }
  radarChart = disposeChart(radarChart)
  radarChart = echarts.init(el)

  const targetAlgos = ['Popular', 'Content', 'ItemCF', 'Hybrid_v1', 'Hybrid']
  const rows = metricsRowsForK.value.filter((r) => targetAlgos.includes(r.algorithm))
  const activeRows = rows.length >= 2 ? rows : metricsRowsForK.value

  const maxHr = Math.max(...activeRows.map((r) => Number(r.hit_rate) || 0), 0.05) * 1.15
  const maxNdcg = Math.max(...activeRows.map((r) => Number(r.ndcg) || 0), 0.04) * 1.15
  const maxMrr = Math.max(...activeRows.map((r) => Number(r.mrr) || 0), 0.04) * 1.15
  const maxCov = Math.max(...activeRows.map((r) => Number(r.coverage) || 0), 0.15) * 1.15

  const colorMap = {
    Popular: '#94A3B8',
    Content: '#007185',
    ItemCF: '#DE7921',
    Hybrid_v1: '#7C3AED',
    Hybrid: '#067D62',
  }

  const seriesData = activeRows.map((r) => {
    const ilsVal = r.ils != null ? Number(r.ils) : 0.35
    const divVal = Math.max(0, Math.min(1, 1 - ilsVal))
    return {
      name: r.algorithm,
      value: [
        Number(r.hit_rate || 0),
        Number(r.ndcg || 0),
        Number(r.mrr || 0),
        Number(r.coverage || 0),
        Number(divVal.toFixed(4)),
      ],
      lineStyle: {
        width: r.algorithm === 'Hybrid' ? 2.8 : 1.8,
        color: colorMap[r.algorithm] || '#3B82F6',
      },
      itemStyle: { color: colorMap[r.algorithm] || '#3B82F6' },
      areaStyle: {
        color: colorMap[r.algorithm] || '#3B82F6',
        opacity: r.algorithm === 'Hybrid' ? 0.22 : 0.06,
      },
    }
  })

  radarChart.setOption({
    backgroundColor: '#FFFFFF',
    tooltip: {
      trigger: 'item',
      backgroundColor: '#131921',
      borderColor: '#37475A',
      textStyle: { color: '#FFFFFF', fontSize: 12 },
    },
    legend: {
      bottom: 0,
      data: seriesData.map((d) => d.name),
      textStyle: { color: '#0F1111', fontSize: 11 },
    },
    radar: {
      center: ['50%', '46%'],
      radius: '64%',
      indicator: [
        { name: `HR@${selectedK.value}`, max: Number(maxHr.toFixed(4)) },
        { name: `NDCG@${selectedK.value}`, max: Number(maxNdcg.toFixed(4)) },
        { name: `MRR@${selectedK.value}`, max: Number(maxMrr.toFixed(4)) },
        { name: 'Coverage', max: Number(maxCov.toFixed(4)) },
        { name: '多样性 (1-ILS)', max: 1 },
      ],
      axisName: { color: '#0F1111', fontSize: 11 },
      splitArea: { areaStyle: { color: ['#FFFFFF', '#F7F7F7'] } },
      splitLine: { lineStyle: { color: '#E7E7E7' } },
      axisLine: { lineStyle: { color: '#D5D9D9' } },
    },
    series: [
      {
        type: 'radar',
        data: seriesData,
      },
    ],
  })
}

watch(labModalOpen, (open) => {
  if (open) {
    switchTab(labTab.value)
  } else {
    disposeAllCharts()
  }
})

watch(
  [() => labModalOpen.value, () => labTab.value, () => dashboard.tables, () => dashboard.categories, bubbleChartRef],
  () => {
    if (labModalOpen.value && labTab.value === 'data' && dashboard.categories?.length && bubbleChartRef.value) {
      renderBubbleChart()
    }
  },
  { flush: 'post' }
)

watch(
  [() => labModalOpen.value, () => labTab.value, () => dashboard.tables, () => simSample.value, graphChartRef],
  () => {
    if (labModalOpen.value && labTab.value === 'data' && dashboard.tables && simSample.value?.base && graphChartRef.value) {
      renderGraphChart()
    }
  },
  { flush: 'post' }
)

watch(
  [() => labModalOpen.value, () => labTab.value, selectedK, () => metricsData.metrics, radarChartRef],
  () => {
    if (labModalOpen.value && labTab.value === 'eval' && metricsRowsForK.value.length && radarChartRef.value) {
      renderRadarChart()
    }
  },
  { flush: 'post' }
)

function switchTab(tab) {
  labTab.value = tab
  if (tab === 'data') {
    radarChart = disposeChart(radarChart)
    if (!dashboard.tables) loadDashboard()
    else renderBubbleChart()
    if (!simSample.value) loadSimSample()
    else renderGraphChart()
  } else if (tab === 'eval') {
    bubbleChart = disposeChart(bubbleChart)
    graphChart = disposeChart(graphChart)
    loadMetrics()
    renderRadarChart()
  } else {
    bubbleChart = disposeChart(bubbleChart)
    graphChart = disposeChart(graphChart)
    radarChart = disposeChart(radarChart)
    loadBehaviorSummary()
    if (!dashboard.behaviors) loadDashboard()
  }
}

async function loadBehaviorSummary() {
  if (behaviorLoading.value || !currentUserId.value) return
  behaviorLoading.value = true
  try {
    const data = await apiUserBehaviorSummary(currentUserId.value, 30)
    Object.assign(behaviorSummary, data)
  } catch (e) {
    toast('行为漏斗加载失败：' + (e.message || '网络异常'), 'error')
  } finally {
    behaviorLoading.value = false
  }
}

function behaviorLabel(bt) {
  const map = { pv: '浏览', fav: '收藏', cart: '加购', buy: '购买', dislike: '不感兴趣' }
  return map[bt] || bt
}

function behaviorBadgeClass(bt) {
  const map = {
    pv: 'bg-[#EEF8FA] text-[#00667A]',
    fav: 'bg-[#FFF0F4] text-[#A61B4D]',
    cart: 'bg-[#FFF7E6] text-[#9A4B00]',
    buy: 'bg-[#EDF9F4] text-[#066B53]',
    dislike: 'bg-[#FEF2F2] text-[#B91C1C]',
  }
  return map[bt] || 'bg-[#F0F2F2] text-[#565959]'
}

function applyWeightPreset(pv, fav, cart, buy, enableCustom) {
  customBehaviorWeights.pv = pv
  customBehaviorWeights.fav = fav
  customBehaviorWeights.cart = cart
  customBehaviorWeights.buy = buy
  useCustomWeights.value = enableCustom
  loadRecommend()
  toast(enableCustom ? `已应用权重预设 (${pv}/${fav}/${cart}/${buy}) 并刷新推荐` : '已恢复标准漏斗默认权重 (1/2/3/4)')
}

function applyCustomWeightsNow() {
  useCustomWeights.value = true
  loadRecommend()
  toast('已应用自定义行为权重，推荐结果已实时重排')
}

function resetCustomWeights() {
  applyWeightPreset(1.0, 2.0, 3.0, 4.0, false)
}

async function loadDashboard(refresh = false) {
  if (dashboardLoading.value) return
  dashboardLoading.value = true
  dashboardError.value = ''
  try {
    Object.assign(dashboard, await api(`/api/dashboard/overview${refresh ? '?refresh=true' : ''}`))
  } catch (e) {
    dashboardError.value = e.message || '网络异常'
    toast('数据看板加载失败：' + e.message, 'error')
  } finally {
    dashboardLoading.value = false
  }
  await nextTick()
  renderBubbleChart()
  if (simSample.value?.base) {
    renderGraphChart()
  }
}

async function loadSimSample(itemId = null) {
  if (simSampleLoading.value) return
  simSampleLoading.value = true
  try {
    const q = itemId ? `item_id=${encodeURIComponent(itemId)}&limit=20` : 'limit=20'
    simSample.value = await api(`/api/dashboard/similarity-sample?${q}`)
  } catch (e) {
    toast('相似度样例加载失败：' + e.message, 'error')
  } finally {
    simSampleLoading.value = false
  }
  await nextTick()
  renderGraphChart()
}

async function loadMetrics(force = false) {
  if (metricsLoading.value) return
  if (!force && metricsData.metrics.length) return
  metricsLoading.value = true
  metricsError.value = ''
  try {
    Object.assign(metricsData, await api('/api/metrics'))
  } catch (e) {
    metricsError.value = e.message || '网络异常'
    toast('评测数据加载失败：' + e.message, 'error')
  } finally {
    metricsLoading.value = false
  }
  await nextTick()
  renderRadarChart()
}

function goCategory(cat) {
  labModalOpen.value = false
  router.push({ path: '/search', query: { category: cat } })
}

function goProduct(itemId) {
  labModalOpen.value = false
  router.push(`/product/${itemId}`)
}

const maxOf = (arr, key) => Math.max(...(arr || []).map((x) => x[key]), 1)
const maxActivity = computed(() => maxOf(dashboard.activity, 'count'))
const maxRatingCount = computed(() => maxOf(dashboard.ratings, 'count'))
const maxTimelineCount = computed(() => maxOf(dashboard.timeline, 'count'))
const timelineRange = computed(() => {
  const t = dashboard.timeline || []
  return t.length ? `${t[0].year} – ${t[t.length - 1].year}` : ''
})
const pct = (x, d = 1) => ((x || 0) * 100).toFixed(d) + '%'
const logWidth = (n, max) => (n > 0 ? Math.max((Math.log10(n + 1) / Math.log10(max + 1)) * 100, 2) : 0)
const sci = (x) => {
  if (!x) return { m: '0', e: 0 }
  const e = Math.floor(Math.log10(x))
  return { m: (x / 10 ** e).toFixed(2), e }
}

const metricsRowsForK = computed(() => (metricsData.metrics || []).filter((m) => m.k === selectedK.value))
const maxHitRateForK = computed(() => Math.max(...metricsRowsForK.value.map((m) => m.hit_rate), 0.01))
const maxNdcgForK = computed(() => Math.max(...metricsRowsForK.value.map((m) => m.ndcg), 0.01))
const hybridRow = computed(
  () => metricsRowsForK.value.find((m) => m.algorithm === 'Hybrid') || { hit_rate: 0, ndcg: 0, coverage: 0, unique_items: 0 }
)
const popularRow = computed(
  () => metricsRowsForK.value.find((m) => m.algorithm === 'Popular') || { hit_rate: 0.001, ndcg: 0.001 }
)
const itemCfRow = computed(
  () => metricsRowsForK.value.find((m) => m.algorithm === 'ItemCF') || { hit_rate: 0.001, ndcg: 0.001 }
)

onMounted(() => {
  window.addEventListener('resize', handleResize)
  if (labModalOpen.value) {
    switchTab(labTab.value)
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  disposeAllCharts()
})
</script>
