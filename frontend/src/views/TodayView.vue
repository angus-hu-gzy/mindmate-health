<template>
  <section class="space-y-5">
    <!-- 未登录引导 -->
    <div
      v-if="!isLoggedIn"
      class="rounded-3xl bg-surface p-6 shadow-soft border border-line space-y-5"
    >
      <div class="space-y-2">
        <p class="text-xs font-medium tracking-wide text-brand-600 uppercase">MindMate</p>
        <h2 class="text-2xl font-semibold tracking-tight text-ink leading-snug">
          看见今日身心状态，<br />找到适合自己的节奏
        </h2>
        <p class="text-sm text-ink-muted leading-relaxed">
          结合 Garmin 穿戴记录与 5 秒主观校准，生成可解释的日常陪伴建议与兴趣探索路径。
        </p>
      </div>

      <div class="flex flex-col sm:flex-row gap-2.5 pt-1">
        <button
          @click="quickStartDemo"
          :disabled="startingDemo"
          class="flex-1 rounded-2xl bg-brand-600 text-white px-5 py-3 text-sm font-medium hover:bg-brand-700 transition disabled:opacity-50"
        >
          {{ startingDemo ? '正在初始化体验数据...' : '一键体验演示模式' }}
        </button>
        <RouterLink
          to="/settings"
          class="inline-flex items-center justify-center rounded-2xl border border-line bg-canvas text-ink px-5 py-3 text-sm font-medium hover:bg-line/40 transition"
        >
          登录 / 注册
        </RouterLink>
      </div>
      <p v-if="errorMsg" class="text-xs text-rose-700">{{ errorMsg }}</p>
    </div>

    <template v-else>
      <!-- 0. 温柔陪伴火花（续火花签到 + 粒子绽放特效） -->
      <div
        v-if="statusData?.spark"
        class="relative overflow-visible rounded-3xl bg-surface p-4 shadow-soft border transition-all duration-500 space-y-3"
        :class="sparkBurst ? 'border-warm-600/50 ring-2 ring-warm-100' : 'border-line'"
      >
        <div class="flex items-center justify-between gap-3">
          <div class="flex items-center gap-3 min-w-0">
            <button
              type="button"
              @click="triggerSparkEffect"
              title="点击重放火花特效"
              class="relative w-11 h-11 rounded-2xl flex items-center justify-center shrink-0 transition cursor-pointer"
              :class="statusData.spark.lit_today ? 'bg-warm-100 text-warm-600 shadow-soft' : 'bg-canvas text-ink-subtle hover:bg-warm-50 hover:text-warm-600'"
            >
              <!-- 双层扩散光环 -->
              <span
                v-if="sparkBurst"
                class="pointer-events-none absolute inset-0 rounded-2xl border-2 border-amber-400 animate-spark-ring"
              ></span>
              <span
                v-if="sparkBurst"
                class="pointer-events-none absolute inset-0 rounded-2xl bg-amber-300/35 animate-spark-ring"
                style="animation-delay: 90ms"
              ></span>

              <!-- 14 颗 360° 绽放火花粒子 -->
              <span
                v-for="p in (sparkBurst ? sparkParticles : [])"
                :key="p.id"
                class="pointer-events-none absolute left-1/2 top-1/2 rounded-full animate-spark-particle z-20"
                :style="{
                  width: p.size + 'px',
                  height: p.size + 'px',
                  backgroundColor: p.color,
                  '--tx': p.tx + 'px',
                  '--ty': p.ty + 'px',
                  animationDelay: p.delay + 'ms'
                }"
              ></span>

              <!-- 上浮 +1 提示 -->
              <span
                v-if="sparkBurst"
                class="pointer-events-none absolute left-1/2 -top-2 whitespace-nowrap px-2 py-0.5 rounded-full bg-amber-500 text-white text-[10px] font-semibold shadow-soft animate-spark-float z-30"
              >
                +1 火花点亮
              </span>

              <svg
                class="w-5 h-5 relative z-10"
                :class="sparkBurst ? 'animate-spark-pop text-amber-500 drop-shadow-[0_0_8px_rgba(245,158,11,0.75)]' : ''"
                viewBox="0 0 24 24"
                fill="currentColor"
              >
                <path d="M12.7 2.4c.2-.3.7-.2.7.2.2 2.4 1.3 4.1 2.9 5.6 1.5 1.4 2.7 3.2 2.7 5.6 0 4-3.1 7.2-7 7.2s-7-3.2-7-7.2c0-2.8 1.5-5.2 3.4-6.9.3-.3.8 0 .7.4-.2 1.1.1 2.2.9 2.9-.2-2.7.7-5.5 2.7-7.8Z" />
              </svg>
            </button>
            <div class="min-w-0">
              <div class="flex items-center gap-1.5 flex-wrap">
                <span class="text-sm font-semibold text-ink tabular-nums">
                  陪伴火花 · 连续 {{ statusData.spark.current_streak }} 天
                </span>
                <span class="px-2 py-0.5 rounded-full text-[10px] font-medium bg-warm-50 text-warm-700 border border-warm-100">
                  {{ statusData.spark.stage_label }}
                </span>
              </div>
              <p class="text-[11px] text-ink-muted truncate mt-0.5">
                {{ statusData.spark.encouragement }}
              </p>
            </div>
          </div>

          <button
            @click="handleLightSpark"
            :disabled="statusData.spark.lit_today || lightingSpark"
            class="shrink-0 rounded-full px-3.5 py-2 text-xs font-medium transition"
            :class="
              statusData.spark.lit_today
                ? 'bg-brand-50 text-brand-700 border border-brand-200/70'
                : 'bg-warm-600 text-white hover:bg-warm-700 shadow-soft'
            "
          >
            {{ statusData.spark.lit_today ? '今日已续 ✓' : (lightingSpark ? '点亮中...' : '点亮火花') }}
          </button>
        </div>

        <!-- 近 7 日火花点阵 + 缓冲保护提示 -->
        <div class="flex items-center justify-between gap-2 pt-1 border-t border-line/60">
          <div class="flex items-center gap-2">
            <div
              v-for="day in statusData.spark.recent_7d"
              :key="day.date"
              class="flex flex-col items-center gap-1"
            >
              <span
                class="w-6 h-6 rounded-full flex items-center justify-center text-[10px] font-medium transition"
                :class="
                  day.lit
                    ? 'bg-warm-600 text-white'
                    : day.bridged_by_shield
                      ? 'bg-brand-50 text-brand-700 border border-brand-200'
                      : day.is_today
                        ? 'bg-canvas border-2 border-dashed border-warm-600/60 text-warm-700'
                        : 'bg-canvas text-ink-subtle'
                "
                :title="day.date"
              >
                {{ day.lit ? '✓' : (day.bridged_by_shield ? '盾' : day.weekday_label) }}
              </span>
              <span class="text-[9px] text-ink-subtle">{{ day.is_today ? '今日' : `周${day.weekday_label}` }}</span>
            </div>
          </div>

          <div class="text-right text-[10px] text-ink-subtle shrink-0 tabular-nums">
            <div>累计 {{ statusData.spark.total_lit_days }} 天</div>
            <div v-if="statusData.spark.shields_available > 0" class="text-brand-700 font-medium">
              缓冲保护 ×{{ statusData.spark.shields_available }}
            </div>
          </div>
        </div>
      </div>

      <!-- 1. 今日状态 Hero 焦点区 -->
      <div class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-4">
        <div class="flex items-start justify-between gap-3">
          <div>
            <p class="text-xs font-medium text-ink-subtle">{{ formattedTodayHeader }}</p>
            <h2 class="text-xl font-semibold tracking-tight text-ink mt-0.5">今日状态概览</h2>
          </div>

          <div class="flex items-center gap-2">
            <span
              v-if="statusData?.latest_metric?.is_demo"
              class="px-2.5 py-1 rounded-full text-[11px] font-medium bg-warm-100 text-warm-700"
            >
              演示数据
            </span>
            <span
              v-else-if="statusData?.latest_metric"
              class="px-2.5 py-1 rounded-full text-[11px] font-medium bg-brand-50 text-brand-700"
            >
              {{ sourceLabel(statusData.latest_metric.source) }}
            </span>
            <button
              @click="loadTodayStatus"
              title="刷新数据"
              class="w-8 h-8 rounded-full border border-line bg-canvas/70 text-ink-muted hover:text-ink flex items-center justify-center transition"
            >
              <svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M21 12a9 9 0 1 1-2.64-6.36" />
                <path d="M21 3v6h-6" />
              </svg>
            </button>
          </div>
        </div>

        <!-- 环形能量焦点 + 核心摘要 -->
        <div class="flex items-center gap-5 pt-1">
          <div class="relative w-[108px] h-[108px] shrink-0">
            <svg class="w-full h-full -rotate-90" viewBox="0 0 100 100">
              <circle
                cx="50"
                cy="50"
                r="42"
                fill="none"
                stroke="#EAE7DF"
                stroke-width="8"
              />
              <circle
                cx="50"
                cy="50"
                r="42"
                fill="none"
                stroke="#156F5A"
                stroke-width="8"
                stroke-linecap="round"
                :stroke-dasharray="RING_CIRCUMFERENCE"
                :stroke-dashoffset="batteryRingOffset"
                class="transition-all duration-500"
              />
            </svg>
            <div class="absolute inset-0 flex flex-col items-center justify-center">
              <span class="text-2xl font-semibold tracking-tight text-ink tabular-nums">
                {{ batteryCurrent ?? '—' }}
              </span>
              <span class="text-[10px] text-ink-subtle mt-0.5">身体电量</span>
            </div>
          </div>

          <div class="flex-1 space-y-2.5 min-w-0">
            <div class="flex items-baseline justify-between border-b border-line/70 pb-2">
              <span class="text-xs text-ink-muted">昨夜睡眠</span>
              <span class="text-sm font-semibold text-ink tabular-nums">
                {{ formatSleep(statusData?.latest_metric?.sleep_minutes) }}
                <span v-if="statusData?.latest_metric?.sleep_score != null" class="text-xs font-normal text-ink-subtle ml-1">
                  {{ statusData.latest_metric.sleep_score }}分
                </span>
              </span>
            </div>
            <div class="flex items-baseline justify-between border-b border-line/70 pb-2">
              <span class="text-xs text-ink-muted">电量区间</span>
              <span class="text-sm font-medium text-ink tabular-nums">
                {{ valueOrMissing(statusData?.latest_metric?.body_battery_low) }} –
                {{ valueOrMissing(statusData?.latest_metric?.body_battery_high) }}
              </span>
            </div>
            <div class="flex items-baseline justify-between">
              <span class="text-xs text-ink-muted">个人基线</span>
              <span
                class="text-xs font-medium"
                :class="statusData?.baseline_7d ? 'text-brand-700' : 'text-ink-subtle'"
              >
                {{ statusData?.baseline_7d ? `已就绪 (${statusData.baseline_7d.sample_days}天)` : '真实样本积累中' }}
              </span>
            </div>
          </div>
        </div>

        <!-- 缺失字段直接可见提示 + 可展开完整溯源 -->
        <div
          v-if="statusData?.latest_metric?.missing_fields?.length"
          class="rounded-2xl bg-warm-50 border border-warm-100 px-3.5 py-2 text-xs text-warm-700"
        >
          未采集字段（未伪造填充）：{{ statusData.latest_metric.missing_fields.join('、') }}
        </div>

        <div class="pt-1 border-t border-line/70">
          <button
            @click="showProvenance = !showProvenance"
            class="w-full flex items-center justify-between text-xs text-ink-muted hover:text-ink transition"
          >
            <span class="truncate pr-2">
              {{ statusData?.completeness?.message || '查看数据来源与完整度说明' }}
            </span>
            <span class="shrink-0 text-[11px] text-ink-subtle">
              {{ showProvenance ? '收起' : '溯源' }}
            </span>
          </button>

          <div
            v-if="showProvenance && statusData?.latest_metric"
            class="mt-2.5 pt-2.5 border-t border-line/60 grid grid-cols-3 gap-2 text-[11px] text-ink-subtle tabular-nums"
          >
            <div>
              <div class="text-ink-muted">记录日期</div>
              <div class="mt-0.5 text-ink">{{ statusData.latest_metric.metric_date }}</div>
            </div>
            <div>
              <div class="text-ink-muted">测量时间</div>
              <div class="mt-0.5 text-ink">{{ formatTime(statusData.latest_metric.measured_at) }}</div>
            </div>
            <div>
              <div class="text-ink-muted">同步时间</div>
              <div class="mt-0.5 text-ink">{{ formatTime(statusData.latest_metric.synced_at) }}</div>
            </div>
          </div>
        </div>
      </div>

      <!-- 2. 生理指标轻量 3 列条 -->
      <div class="grid grid-cols-3 gap-2.5">
        <div class="rounded-2xl bg-surface p-3.5 shadow-soft border border-line">
          <div class="text-[11px] text-ink-muted">静息心率</div>
          <div class="mt-1.5 text-lg font-semibold text-ink tabular-nums">
            {{ statusData?.latest_metric?.resting_hr ?? '—' }}
            <span class="text-[11px] font-normal text-ink-subtle">bpm</span>
          </div>
        </div>

        <div class="rounded-2xl bg-surface p-3.5 shadow-soft border border-line">
          <div class="text-[11px] text-ink-muted">平均压力</div>
          <div class="mt-1.5 text-lg font-semibold text-ink tabular-nums">
            {{ statusData?.latest_metric?.stress_avg ?? '—' }}
            <span class="text-[11px] font-normal text-ink-subtle">/100</span>
          </div>
        </div>

        <div class="rounded-2xl bg-surface p-3.5 shadow-soft border border-line">
          <div class="text-[11px] text-ink-muted">今日步数</div>
          <div class="mt-1.5 text-lg font-semibold text-ink tabular-nums">
            {{ formatSteps(statusData?.latest_metric?.steps) }}
          </div>
        </div>
      </div>

      <!-- 2.5 可解释身心状态综合评分 -->
      <div
        v-if="statusData?.wellness_score"
        class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-3"
      >
        <div class="flex items-center justify-between gap-2">
          <div>
            <div class="flex items-center gap-2">
              <h3 class="text-sm font-semibold text-ink">身心状态综合评估</h3>
              <span class="px-2 py-0.5 rounded-full text-[11px] font-medium bg-brand-50 text-brand-700">
                {{ statusData.wellness_score.level }}
              </span>
              <span
                v-if="statusData.wellness_score.is_demo_based"
                class="px-2 py-0.5 rounded-full text-[10px] font-medium bg-warm-100 text-warm-700"
              >
                含演示数据
              </span>
            </div>
            <p class="text-[11px] text-ink-muted mt-0.5">
              {{ statusData.wellness_score.formula_note }}
            </p>
          </div>

          <div class="text-right shrink-0">
            <div class="text-2xl font-semibold text-brand-700 tabular-nums">
              {{ statusData.wellness_score.total_score ?? '—' }}
              <span v-if="statusData.wellness_score.total_score != null" class="text-xs font-normal text-ink-subtle">/100</span>
            </div>
            <button
              @click="showScoreBasis = !showScoreBasis"
              class="text-[11px] text-brand-700 hover:underline"
            >
              {{ showScoreBasis ? '收起依据' : '查看计算依据' }}
            </button>
          </div>
        </div>

        <div v-if="showScoreBasis" class="pt-2 border-t border-line/70 space-y-2.5">
          <div
            v-for="dim in statusData.wellness_score.dimensions"
            :key="dim.key"
            class="rounded-2xl bg-canvas p-3 space-y-1.5"
          >
            <div class="flex items-center justify-between text-xs">
              <span class="font-medium text-ink">
                {{ dim.label }}
                <span class="text-[11px] font-normal text-ink-subtle ml-1">
                  {{ dim.available ? `有效权重 ${dim.effective_weight_pct}%` : '缺失未计分' }}
                </span>
              </span>
              <span class="font-semibold tabular-nums" :class="dim.available ? 'text-brand-700' : 'text-ink-subtle'">
                {{ dim.score != null ? `${dim.score} 分` : '—' }}
              </span>
            </div>
            <div v-if="dim.available" class="h-1.5 w-full rounded-full bg-line overflow-hidden">
              <div class="h-full rounded-full bg-brand-600" :style="{ width: `${dim.score}%` }"></div>
            </div>
            <p class="text-[11px] text-ink-muted leading-relaxed">{{ dim.basis }}</p>
          </div>
          <p class="text-[11px] text-ink-subtle leading-relaxed">
            {{ statusData.wellness_score.disclaimer }}
          </p>
        </div>
      </div>

      <!-- 2.8 体重与体脂实测（按实际测量时间） -->
      <div class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-3">
        <div class="flex items-center justify-between">
          <div>
            <h3 class="text-sm font-semibold text-ink">体重与体脂实测</h3>
            <p class="text-[11px] text-ink-subtle mt-0.5">严格按实际测量时间保存，不插值补全</p>
          </div>
          <button
            @click="showBodyForm = !showBodyForm"
            class="text-xs font-medium px-3 py-1.5 rounded-full transition"
            :class="showBodyForm ? 'bg-canvas text-ink-muted' : 'bg-brand-50 text-brand-700 hover:bg-brand-100'"
          >
            {{ showBodyForm ? '收起' : '+ 记录实测' }}
          </button>
        </div>

        <div v-if="statusData?.latest_body_measurement" class="grid grid-cols-2 gap-2.5">
          <div class="rounded-2xl bg-canvas px-3.5 py-2.5">
            <div class="text-[11px] text-ink-muted">最近实测体重</div>
            <div class="mt-1 text-base font-semibold text-ink tabular-nums">
              {{ statusData.latest_body_measurement.weight_kg != null ? `${statusData.latest_body_measurement.weight_kg} kg` : '未测' }}
            </div>
          </div>
          <div class="rounded-2xl bg-canvas px-3.5 py-2.5">
            <div class="text-[11px] text-ink-muted">最近实测体脂</div>
            <div class="mt-1 text-base font-semibold text-ink tabular-nums">
              {{ statusData.latest_body_measurement.body_fat_pct != null ? `${statusData.latest_body_measurement.body_fat_pct}%` : '未测' }}
            </div>
          </div>
          <div class="col-span-2 text-[11px] text-ink-subtle tabular-nums">
            实测时间：{{ formatDateTime(statusData.latest_body_measurement.measured_at) }}
            <span v-if="statusData.latest_body_measurement.note"> · {{ statusData.latest_body_measurement.note }}</span>
          </div>
        </div>
        <p v-else class="text-xs text-ink-subtle">
          暂无体重或体脂实测记录，点右上角「+ 记录实测」录入当次测量值与时间。
        </p>

        <div v-if="showBodyForm" class="rounded-2xl bg-canvas p-3.5 border border-line/80 space-y-2.5">
          <div class="grid grid-cols-2 gap-2">
            <label class="text-xs text-ink-muted space-y-1">
              <span>体重（kg）</span>
              <input
                v-model.number="bodyForm.weight_kg"
                type="number"
                step="0.1"
                min="25"
                max="250"
                placeholder="如 64.5"
                class="w-full rounded-xl border border-line bg-surface px-3 py-2 text-sm text-ink tabular-nums"
              />
            </label>
            <label class="text-xs text-ink-muted space-y-1">
              <span>体脂率（%）</span>
              <input
                v-model.number="bodyForm.body_fat_pct"
                type="number"
                step="0.1"
                min="3"
                max="65"
                placeholder="如 18.2"
                class="w-full rounded-xl border border-line bg-surface px-3 py-2 text-sm text-ink tabular-nums"
              />
            </label>
          </div>
          <label class="block text-xs text-ink-muted space-y-1">
            <span>实际测量时间（留空则使用当前时间）</span>
            <input
              v-model="bodyForm.measured_at"
              type="datetime-local"
              class="w-full rounded-xl border border-line bg-surface px-3 py-2 text-sm text-ink tabular-nums"
            />
          </label>
          <input
            v-model="bodyForm.note"
            type="text"
            placeholder="可选备注，如：晨起空腹称重"
            maxlength="120"
            class="w-full rounded-xl border border-line bg-surface px-3 py-2 text-xs text-ink"
          />
          <button
            @click="submitBodyMeasurement"
            :disabled="submittingBody"
            class="w-full rounded-xl bg-slate-900 text-white py-2.5 text-sm font-medium disabled:opacity-50"
          >
            {{ submittingBody ? '保存中...' : '保存本次实测' }}
          </button>
        </div>
      </div>

      <!-- 3. 7 日真实个人基线（仅样本足够时展示） -->
      <div
        v-if="statusData?.baseline_7d"
        class="rounded-2xl bg-brand-50/90 px-4 py-3.5 border border-brand-200/70 space-y-1.5"
      >
        <div class="text-xs font-semibold text-brand-700">
          近 7 日个人基线 · {{ statusData.baseline_7d.sample_days }} 天真实穿戴样本
        </div>
        <div class="grid grid-cols-3 gap-2 text-xs text-brand-700/90 tabular-nums">
          <div>睡眠 {{ formatSleep(statusData.baseline_7d.avg_sleep_minutes) }}</div>
          <div>心率 {{ valueOrMissing(statusData.baseline_7d.avg_resting_hr, ' bpm') }}</div>
          <div>步数 {{ formatSteps(statusData.baseline_7d.avg_steps) }}</div>
        </div>
      </div>

      <!-- 4. 日内能量变化曲线 -->
      <div
        v-if="statusData?.recent_samples?.length"
        class="rounded-3xl bg-surface p-4 shadow-soft border border-line space-y-2"
      >
        <div class="flex items-center justify-between px-1">
          <h3 class="text-sm font-semibold text-ink">日内能量曲线</h3>
          <span
            v-if="statusData.recent_samples.some((s) => s.is_demo)"
            class="text-[11px] text-warm-700"
          >
            含演示采样
          </span>
        </div>
        <EChartBox :option="sampleChartOption" height="175px" />
      </div>

      <!-- 5. 主观状态校准（拇指点按刻度条，告别原生下拉框） -->
      <div class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-4">
        <div class="flex items-baseline justify-between">
          <div>
            <h3 class="text-sm font-semibold text-ink">此刻主观校准</h3>
            <p class="text-xs text-ink-muted mt-0.5">生理指标不等同于情绪，点选你此刻的真实感受</p>
          </div>
        </div>

        <div class="space-y-3">
          <div
            v-for="dim in checkinDimensions"
            :key="dim.key"
            class="flex items-center justify-between gap-3"
          >
            <div class="w-16 shrink-0">
              <span class="text-xs font-medium text-ink">{{ dim.label }}</span>
              <span class="block text-[10px] text-ink-subtle">{{ dim.scaleLabels[checkinForm[dim.key] - 1] }}</span>
            </div>
            <div class="flex-1 grid grid-cols-5 gap-1.5">
              <button
                v-for="n in 5"
                :key="n"
                type="button"
                @click="checkinForm[dim.key] = n"
                class="h-9 rounded-xl text-xs font-medium tabular-nums transition"
                :class="
                  checkinForm[dim.key] === n
                    ? 'bg-brand-600 text-white shadow-soft'
                    : 'bg-canvas text-ink-muted hover:bg-line/60'
                "
              >
                {{ n }}
              </button>
            </div>
          </div>
        </div>

        <div class="flex flex-wrap gap-1.5 pt-0.5">
          <button
            v-for="tag in quickTags"
            :key="tag"
            type="button"
            @click="toggleTag(tag)"
            class="px-3 py-1.5 rounded-full text-xs transition"
            :class="
              checkinForm.mood_tags.includes(tag)
                ? 'bg-slate-900 text-white font-medium'
                : 'bg-canvas text-ink-muted hover:text-ink'
            "
          >
            {{ tag }}
          </button>
        </div>

        <div class="flex gap-2">
          <input
            v-model="checkinForm.note"
            type="text"
            placeholder="可选：记一句当下感受或原因"
            class="flex-1 rounded-2xl border border-line bg-canvas/60 px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-subtle focus:outline-none focus:border-brand-500 focus:bg-surface transition"
          />
          <button
            @click="submitCheckin"
            :disabled="submittingCheckin"
            class="shrink-0 rounded-2xl bg-brand-600 text-white px-4 py-2.5 text-sm font-medium hover:bg-brand-700 transition disabled:opacity-60"
          >
            {{ submittingCheckin ? '保存中' : '记录' }}
          </button>
        </div>

        <!-- 近期主观记录 -->
        <div
          v-if="statusData?.mood_checkins?.length"
          class="pt-3 border-t border-line/70 space-y-2.5"
        >
          <div class="text-[11px] font-medium text-ink-subtle">近期感受</div>
          <div
            v-for="c in statusData.mood_checkins"
            :key="c.id"
            class="flex items-start justify-between gap-3 text-xs py-1.5 border-b border-line/40 last:border-b-0"
          >
            <div class="space-y-1 min-w-0">
              <div class="text-ink tabular-nums">
                精力 {{ c.energy_level }} · 心情 {{ c.mood_valence }} · 紧绷 {{ c.stress_feeling ?? '—' }}
              </div>
              <div v-if="c.mood_tags?.length || c.note" class="flex flex-wrap items-center gap-1.5 text-[11px] text-ink-muted">
                <span
                  v-for="t in c.mood_tags"
                  :key="t"
                  class="px-2 py-0.5 rounded-full bg-canvas text-ink-muted"
                >
                  {{ t }}
                </span>
                <span v-if="c.note" class="truncate">{{ c.note }}</span>
              </div>
            </div>
            <span class="text-[11px] shrink-0" :class="c.is_demo ? 'text-warm-700' : 'text-ink-subtle'">
              {{ c.is_demo ? '演示' : formatTime(c.checked_at) }}
            </span>
          </div>
        </div>
      </div>

      <!-- 6. 活动时间线优先展示，录入按需展开 -->
      <div class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-4">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-semibold text-ink">今日活动时间线</h3>
          <button
            @click="showActivityForm = !showActivityForm"
            class="text-xs font-medium px-3 py-1.5 rounded-full transition"
            :class="
              showActivityForm
                ? 'bg-canvas text-ink-muted'
                : 'bg-brand-50 text-brand-700 hover:bg-brand-100'
            "
          >
            {{ showActivityForm ? '收起' : '+ 补充活动' }}
          </button>
        </div>

        <!-- 按需展开的新增表单 -->
        <div
          v-if="showActivityForm"
          class="rounded-2xl bg-canvas p-3.5 space-y-2.5 border border-line/80"
        >
          <div class="grid grid-cols-2 gap-2">
            <select
              v-model="activityForm.activity_type"
              class="rounded-xl border border-line px-3 py-2 bg-surface text-sm text-ink"
            >
              <option value="study">自习 / 课程</option>
              <option value="walking">散步</option>
              <option value="running">跑步 / 运动</option>
              <option value="music">音乐 / 创作</option>
              <option value="social">社交交流</option>
              <option value="rest">休息 / 小睡</option>
            </select>
            <input
              v-model.number="activityForm.duration_minutes"
              type="number"
              min="1"
              max="720"
              placeholder="时长（分钟）"
              class="rounded-xl border border-line px-3 py-2 bg-surface text-sm text-ink"
            />
          </div>
          <input
            v-model="activityForm.title"
            type="text"
            placeholder="如：图书馆高数复习 / 操场慢走"
            class="w-full rounded-xl border border-line px-3 py-2 bg-surface text-sm text-ink"
          />
          <button
            @click="submitActivity"
            :disabled="submittingActivity || !activityForm.title.trim()"
            class="w-full rounded-xl bg-slate-900 text-white py-2.5 text-sm font-medium disabled:opacity-50"
          >
            {{ submittingActivity ? '记录中...' : '添加到时间线' }}
          </button>
        </div>

        <!-- 时间线列表 -->
        <div v-if="statusData?.timeline_activities?.length" class="relative pl-4 space-y-3.5 before:content-[''] before:absolute before:left-[5px] before:top-2 before:bottom-2 before:w-px before:bg-line">
          <div
            v-for="act in statusData.timeline_activities"
            :key="act.id"
            class="relative flex items-start justify-between gap-3"
          >
            <span class="absolute -left-4 top-1.5 w-2.5 h-2.5 rounded-full bg-brand-500 ring-4 ring-surface"></span>
            <div class="min-w-0">
              <div class="text-sm font-medium text-ink truncate">{{ act.title }}</div>
              <div class="text-xs text-ink-muted mt-0.5 tabular-nums">
                {{ activityTypeLabel(act.activity_type) }} · {{ act.duration_minutes ?? '—' }} 分钟 · {{ formatTime(act.started_at) }}
              </div>
            </div>
            <span
              class="shrink-0 text-[11px] px-2 py-0.5 rounded-full"
              :class="act.is_demo ? 'bg-warm-100 text-warm-700' : 'bg-canvas text-ink-muted'"
            >
              {{ act.is_demo ? '演示' : sourceLabel(act.source) }}
            </span>
          </div>
        </div>
        <p v-else class="text-xs text-ink-subtle py-2">
          今天还没有活动记录，点击右上角「+ 补充活动」即可记下学习、运动或休息片段。
        </p>
      </div>

      <p v-if="feedbackMsg" class="text-xs text-brand-700 text-center font-medium">{{ feedbackMsg }}</p>
      <p v-if="errorMsg" class="text-xs text-rose-700 text-center">{{ errorMsg }}</p>
    </template>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { apiRequest, getAuthToken, setAuthToken } from '../api/client'
import EChartBox from '../components/EChartBox.vue'

const RING_CIRCUMFERENCE = 2 * Math.PI * 42

const isLoggedIn = ref(Boolean(getAuthToken()))
const statusData = ref(null)
const feedbackMsg = ref('')
const errorMsg = ref('')
const startingDemo = ref(false)
const submittingCheckin = ref(false)
const submittingActivity = ref(false)
const showProvenance = ref(false)
const showActivityForm = ref(false)
const showScoreBasis = ref(false)
const showBodyForm = ref(false)
const submittingBody = ref(false)
const lightingSpark = ref(false)
const sparkBurst = ref(false)
let sparkTimer = null

const SPARK_COLORS = ['#F59E0B', '#FB923C', '#EA580C', '#FBBF24', '#1C8A70', '#FDE047']
const sparkParticles = Array.from({ length: 14 }, (_, i) => {
  const angle = (Math.PI * 2 * i) / 14 + (i % 2 === 0 ? 0.12 : -0.12)
  const dist = 34 + (i % 3) * 14
  return {
    id: i,
    tx: Math.round(Math.cos(angle) * dist),
    ty: Math.round(Math.sin(angle) * dist) - 6,
    size: 5 + (i % 3) * 2,
    color: SPARK_COLORS[i % SPARK_COLORS.length],
    delay: (i % 4) * 25
  }
})

function playSparkChime() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext
    if (!AudioCtx) return
    const ctx = new AudioCtx()
    const notes = [523.25, 659.25, 783.99] // C5 -> E5 -> G5
    notes.forEach((freq, idx) => {
      const osc = ctx.createOscillator()
      const gain = ctx.createGain()
      osc.type = 'triangle'
      osc.frequency.value = freq
      const start = ctx.currentTime + idx * 0.065
      gain.gain.setValueAtTime(0.001, start)
      gain.gain.exponentialRampToValueAtTime(0.08, start + 0.02)
      gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.32)
      osc.connect(gain)
      gain.connect(ctx.destination)
      osc.start(start)
      osc.stop(start + 0.34)
    })
  } catch {
    // 浏览器禁止自动音频时静默忽略
  }
}

function triggerSparkEffect() {
  if (sparkTimer) clearTimeout(sparkTimer)
  sparkBurst.value = false
  requestAnimationFrame(() => {
    sparkBurst.value = true
    playSparkChime()
    sparkTimer = setTimeout(() => {
      sparkBurst.value = false
    }, 1100)
  })
}

const bodyForm = reactive({
  weight_kg: null,
  body_fat_pct: null,
  measured_at: '',
  note: ''
})

const checkinDimensions = [
  { key: 'energy_level', label: '精力', scaleLabels: ['耗尽', '偏低', '一般', '不错', '充沛'] },
  { key: 'mood_valence', label: '心情', scaleLabels: ['低落', '偏闷', '平稳', '愉悦', '明亮'] },
  { key: 'stress_feeling', label: '紧绷', scaleLabels: ['松弛', '轻松', '微紧', '偏紧', '高压'] }
]

const quickTags = ['轻松', '专注', '用脑疲劳', '困倦', '紧绷', '有成就感']

const checkinForm = reactive({
  energy_level: 3,
  mood_valence: 3,
  stress_feeling: 3,
  mood_tags: [],
  note: ''
})

const activityForm = reactive({
  activity_type: 'study',
  title: '',
  duration_minutes: 45
})

const formattedTodayHeader = computed(() => {
  const now = new Date()
  return now.toLocaleDateString('zh-CN', { month: 'long', day: 'numeric', weekday: 'long' })
})

const batteryCurrent = computed(() => statusData.value?.latest_metric?.body_battery_current ?? null)

const batteryRingOffset = computed(() => {
  const val = batteryCurrent.value
  if (val === null || val === undefined) return RING_CIRCUMFERENCE
  const clamped = Math.max(0, Math.min(100, Number(val)))
  return RING_CIRCUMFERENCE * (1 - clamped / 100)
})

async function quickStartDemo() {
  startingDemo.value = true
  errorMsg.value = ''
  try {
    let authRes
    try {
      authRes = await apiRequest('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username: 'demo_student', password: 'demo123456' })
      })
    } catch {
      authRes = await apiRequest('/auth/register', {
        method: 'POST',
        body: JSON.stringify({
          username: 'demo_student',
          password: 'demo123456',
          nickname: '体验同学',
          timezone: 'Asia/Shanghai'
        })
      })
    }
    setAuthToken(authRes.access_token)
    isLoggedIn.value = true
    await apiRequest('/demo/seed', { method: 'POST' })
    const existingInterests = await apiRequest('/interests').catch(() => [])
    if (!existingInterests.length) {
      const starters = [
        { name: '校园慢跑', category: 'movement', origin: 'preset' },
        { name: '黄昏散步摄影', category: 'outdoors', origin: 'preset' },
        { name: '手账与涂鸦', category: 'creative', origin: 'preset' }
      ]
      for (const item of starters) {
        await apiRequest('/interests', { method: 'POST', body: JSON.stringify(item) }).catch(() => {})
      }
    }
    await loadTodayStatus()
  } catch (err) {
    errorMsg.value = err.message || '初始化演示模式失败'
  } finally {
    startingDemo.value = false
  }
}

function toggleTag(tag) {
  const idx = checkinForm.mood_tags.indexOf(tag)
  if (idx >= 0) {
    checkinForm.mood_tags.splice(idx, 1)
  } else {
    checkinForm.mood_tags.push(tag)
  }
}

function sourceLabel(src) {
  const map = {
    garmin_file: 'Garmin 导入',
    garmin_personal_api: 'Garmin API',
    manual: '手动记录',
    demo: '演示数据'
  }
  return map[src] || src
}

function activityTypeLabel(type) {
  const map = {
    study: '自习 / 课程',
    walking: '散步',
    running: '跑步 / 运动',
    music: '音乐 / 创作',
    social: '社交交流',
    rest: '休息 / 小睡'
  }
  return map[type] || type
}

function valueOrMissing(val, unit = '') {
  if (val === null || val === undefined) return '—'
  return `${val}${unit}`
}

function formatSleep(mins) {
  if (mins === null || mins === undefined) return '—'
  const h = Math.floor(mins / 60)
  const m = String(Math.round(mins % 60)).padStart(2, '0')
  return `${h}h ${m}m`
}

function formatSteps(steps) {
  if (steps === null || steps === undefined) return '—'
  return Number(steps).toLocaleString('zh-CN')
}

function formatTime(isoStr) {
  if (!isoStr) return '-'
  const d = new Date(isoStr)
  return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

function formatDateTime(isoStr) {
  if (!isoStr) return '-'
  const d = new Date(isoStr)
  return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

async function submitBodyMeasurement() {
  errorMsg.value = ''
  feedbackMsg.value = ''
  if (!bodyForm.weight_kg && !bodyForm.body_fat_pct) {
    errorMsg.value = '请至少填写体重或体脂率中的一项'
    return
  }
  submittingBody.value = true
  try {
    const payload = {
      weight_kg: bodyForm.weight_kg || null,
      body_fat_pct: bodyForm.body_fat_pct || null,
      measured_at: bodyForm.measured_at ? new Date(bodyForm.measured_at).toISOString() : null,
      note: bodyForm.note.trim() || null
    }
    await apiRequest('/body-measurements', {
      method: 'POST',
      body: JSON.stringify(payload)
    })
    bodyForm.weight_kg = null
    bodyForm.body_fat_pct = null
    bodyForm.measured_at = ''
    bodyForm.note = ''
    showBodyForm.value = false
    feedbackMsg.value = '体成分实测记录已保存'
    await loadTodayStatus()
  } catch (e) {
    errorMsg.value = e.message
  } finally {
    submittingBody.value = false
  }
}

const sampleChartOption = computed(() => {
  const samples = statusData.value?.recent_samples || []
  return {
    tooltip: { trigger: 'axis' },
    grid: { left: 30, right: 14, top: 14, bottom: 24 },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: samples.map((s) => formatTime(s.sample_time)),
      axisLine: { lineStyle: { color: '#E8E5DC' } },
      axisTick: { show: false },
      axisLabel: { fontSize: 10, color: '#8B9590' }
    },
    yAxis: {
      type: 'value',
      splitLine: { lineStyle: { color: '#F0EDE5', type: 'dashed' } },
      axisLabel: { fontSize: 10, color: '#8B9590' }
    },
    series: [
      {
        name: '身体电量',
        type: 'line',
        smooth: true,
        symbol: 'circle',
        symbolSize: 6,
        lineStyle: { width: 2.5, color: '#156F5A' },
        itemStyle: { color: '#156F5A', borderColor: '#FFFFFF', borderWidth: 2 },
        data: samples.map((s) => s.value_num),
        areaStyle: {
          color: {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: 'rgba(21, 111, 90, 0.22)' },
              { offset: 1, color: 'rgba(21, 111, 90, 0.01)' }
            ]
          }
        }
      }
    ]
  }
})

async function handleLightSpark() {
  if (lightingSpark.value) return
  lightingSpark.value = true
  errorMsg.value = ''
  feedbackMsg.value = ''
  try {
    const spark = await apiRequest('/spark/checkin', { method: 'POST' })
    if (statusData.value) {
      statusData.value.spark = spark
    }
    triggerSparkEffect()
    feedbackMsg.value = `今日陪伴火花已点亮（连续 ${spark.current_streak} 天）`
  } catch (e) {
    errorMsg.value = e.message
  } finally {
    lightingSpark.value = false
  }
}

async function loadTodayStatus() {
  if (!getAuthToken()) {
    isLoggedIn.value = false
    return
  }
  errorMsg.value = ''
  try {
    statusData.value = await apiRequest('/status/today')
  } catch (e) {
    errorMsg.value = e.message
  }
}

async function submitCheckin() {
  errorMsg.value = ''
  feedbackMsg.value = ''
  submittingCheckin.value = true
  try {
    await apiRequest('/checkins', {
      method: 'POST',
      body: JSON.stringify({
        energy_level: checkinForm.energy_level,
        mood_valence: checkinForm.mood_valence,
        stress_feeling: checkinForm.stress_feeling,
        mood_tags: checkinForm.mood_tags,
        note: checkinForm.note || null
      })
    })
    checkinForm.note = ''
    checkinForm.mood_tags = []
    feedbackMsg.value = '主观校准已保存'
    await loadTodayStatus()
  } catch (e) {
    errorMsg.value = e.message
  } finally {
    submittingCheckin.value = false
  }
}

async function submitActivity() {
  errorMsg.value = ''
  feedbackMsg.value = ''
  submittingActivity.value = true
  try {
    const idempotencyKey =
      typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : `manual-${Date.now()}-${Math.random().toString(16).slice(2)}`
    await apiRequest('/activities', {
      method: 'POST',
      body: JSON.stringify({
        idempotency_key: idempotencyKey,
        activity_type: activityForm.activity_type,
        title: activityForm.title.trim(),
        started_at: new Date().toISOString(),
        duration_minutes: activityForm.duration_minutes || 30
      })
    })
    activityForm.title = ''
    showActivityForm.value = false
    feedbackMsg.value = '活动已记录到今日时间线'
    await loadTodayStatus()
  } catch (e) {
    errorMsg.value = e.message
  } finally {
    submittingActivity.value = false
  }
}

onMounted(loadTodayStatus)
</script>
