<script setup>
/**
 * CPU / RAM / Disk over time: a line chart drawn with plain SVG (no chart library).
 *
 * Design rules followed (from the data-viz checklist):
 *  - one y-axis (0-100%): all three series share the same unit
 *  - colours: the first three slots of a palette that was checked for colour-blind
 *    safety; they're never the status colours (green/amber/red mean "health")
 *  - colour is never the only clue: legend + a label at the end of each line,
 *    and a hidden table version for screen readers
 *  - hover anywhere on the chart: a vertical guide line + tooltip with all values
 */
import { computed, ref } from 'vue'

const props = defineProps({
  // Health reports, any order: [{ received_at, cpu_percent, ram_percent, disk_percent }]
  points: { type: Array, required: true },
})

const SERIES = [
  { key: 'cpu_percent', label: 'CPU', color: 'var(--series-1)' },
  { key: 'ram_percent', label: 'RAM', color: 'var(--series-2)' },
  { key: 'disk_percent', label: 'Disk', color: 'var(--series-3)' },
]

// Drawing area (SVG units; the SVG scales to its container's width).
const W = 640
const H = 220
const PAD = { top: 12, right: 52, bottom: 26, left: 36 }
const plotW = W - PAD.left - PAD.right
const plotH = H - PAD.top - PAD.bottom

const sorted = computed(() =>
  [...props.points]
    .map((p) => ({ ...p, t: new Date(p.received_at).getTime() }))
    .sort((a, b) => a.t - b.t),
)

const tMin = computed(() => sorted.value[0]?.t ?? 0)
const tMax = computed(() => sorted.value.at(-1)?.t ?? 1)

function x(t) {
  const span = tMax.value - tMin.value || 1
  return PAD.left + ((t - tMin.value) / span) * plotW
}
function y(percent) {
  return PAD.top + plotH - (Math.min(100, Math.max(0, percent)) / 100) * plotH
}

const lines = computed(() =>
  SERIES.map((s) => {
    const d = sorted.value
      .map((p, i) => `${i === 0 ? 'M' : 'L'}${x(p.t).toFixed(1)},${y(p[s.key]).toFixed(1)}`)
      .join(' ')
    const last = sorted.value.at(-1)
    return { ...s, d, endY: last ? y(last[s.key]) : 0, endValue: last ? last[s.key] : null }
  }),
)

// Direct labels at the right end; nudge them apart if two lines end close together.
const endLabels = computed(() => {
  const labels = lines.value.map((l) => ({ ...l, labelY: l.endY })).sort((a, b) => a.labelY - b.labelY)
  for (let i = 1; i < labels.length; i++) {
    if (labels[i].labelY - labels[i - 1].labelY < 13) labels[i].labelY = labels[i - 1].labelY + 13
  }
  return labels
})

const GRID = [0, 25, 50, 75, 100]

function timeLabel(t) {
  return new Date(t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}
const xTicks = computed(() => {
  if (sorted.value.length < 2) return []
  return [0, 0.5, 1].map((f) => {
    const t = tMin.value + f * (tMax.value - tMin.value)
    return { t, x: x(t), label: timeLabel(t), anchor: f === 0 ? 'start' : f === 1 ? 'end' : 'middle' }
  })
})

// --- Hover: snap to the nearest report --------------------------------------
const hover = ref(null) // index into sorted
const svgEl = ref(null)

function onMove(event) {
  const rect = svgEl.value.getBoundingClientRect()
  const svgX = ((event.clientX - rect.left) / rect.width) * W
  let best = 0
  sorted.value.forEach((p, i) => {
    if (Math.abs(x(p.t) - svgX) < Math.abs(x(sorted.value[best].t) - svgX)) best = i
  })
  hover.value = sorted.value.length ? best : null
}

const hovered = computed(() => (hover.value == null ? null : sorted.value[hover.value]))
const tooltipLeft = computed(() => (hovered.value ? `${(x(hovered.value.t) / W) * 100}%` : '0'))
const tooltipFlip = computed(() => hovered.value && x(hovered.value.t) > W * 0.6)
</script>

<template>
  <div class="viz-root">
    <div class="viz-legend" aria-hidden="true">
      <span v-for="s in SERIES" :key="s.key"><i :style="{ background: s.color }"></i>{{ s.label }}</span>
    </div>

    <p v-if="sorted.length < 2" class="muted">Not enough health reports yet to draw a chart.</p>

    <div v-else class="viz-frame">
      <svg
        ref="svgEl"
        :viewBox="`0 0 ${W} ${H}`"
        role="img"
        :aria-label="`CPU, RAM and disk usage from ${timeLabel(tMin)} to ${timeLabel(tMax)}`"
        @mousemove="onMove"
        @mouseleave="hover = null"
      >
        <!-- recessive grid + y axis labels -->
        <g class="viz-grid">
          <line v-for="g in GRID" :key="g" :x1="PAD.left" :x2="PAD.left + plotW" :y1="y(g)" :y2="y(g)" />
        </g>
        <g class="viz-axis">
          <text v-for="g in GRID" :key="g" :x="PAD.left - 6" :y="y(g) + 4" text-anchor="end">{{ g }}%</text>
          <text v-for="tick in xTicks" :key="tick.t" :x="tick.x" :y="H - 6" :text-anchor="tick.anchor">
            {{ tick.label }}
          </text>
        </g>

        <path v-for="l in lines" :key="l.key" :d="l.d" class="viz-line" :stroke="l.color" />

        <!-- direct labels at the end of each line -->
        <g class="viz-end-labels">
          <g v-for="l in endLabels" :key="l.key">
            <circle :cx="PAD.left + plotW" :cy="l.endY" r="4" :fill="l.color" class="viz-dot" />
            <text :x="PAD.left + plotW + 8" :y="l.labelY + 4">{{ l.label }}</text>
          </g>
        </g>

        <!-- hover guide -->
        <g v-if="hovered">
          <line class="viz-crosshair" :x1="x(hovered.t)" :x2="x(hovered.t)" :y1="PAD.top" :y2="PAD.top + plotH" />
          <circle v-for="s in SERIES" :key="s.key" :cx="x(hovered.t)" :cy="y(hovered[s.key])" r="4"
                  :fill="s.color" class="viz-dot" />
        </g>
        <!-- full-size invisible area so hovering works anywhere, not only on the thin lines -->
        <rect :x="PAD.left" :y="PAD.top" :width="plotW" :height="plotH" fill="transparent" />
      </svg>

      <div v-if="hovered" class="viz-tooltip" :class="{ flip: tooltipFlip }" :style="{ left: tooltipLeft }">
        <strong>{{ new Date(hovered.t).toLocaleString() }}</strong>
        <span v-for="s in SERIES" :key="s.key"><i :style="{ background: s.color }"></i>{{ s.label }}
          <b>{{ Math.round(hovered[s.key]) }}%</b></span>
      </div>
    </div>

    <!-- The same data as a table, for screen readers. The hiding goes on a wrapper
         div: a <table> ignores the 1px height and would stretch the page (found in a
         screenshot: hundreds of pixels of empty space under the device page). -->
    <div class="sr-only">
    <table>
      <caption>Health history</caption>
      <thead><tr><th>Time</th><th v-for="s in SERIES" :key="s.key">{{ s.label }}</th></tr></thead>
      <tbody>
        <tr v-for="p in sorted" :key="p.t">
          <td>{{ new Date(p.t).toLocaleString() }}</td>
          <td v-for="s in SERIES" :key="s.key">{{ Math.round(p[s.key]) }}%</td>
        </tr>
      </tbody>
    </table>
    </div>
  </div>
</template>

<style scoped>
.viz-root {
  /* Categorical slots 1-3 of the validated reference palette (light mode). */
  --series-1: #2a78d6;
  --series-2: #eb6834;
  --series-3: #1baf7a;
  --viz-surface: var(--surface);
}
/* Same hues, a step lighter so the lines stand out on the dark card. */
:global(:root[data-theme='dark']) .viz-root {
  --series-1: #4f94e8;
  --series-2: #f07a4a;
  --series-3: #2cc28c;
}
.viz-legend { display: flex; gap: 1rem; font-size: 0.8rem; color: var(--text); margin-bottom: 0.4rem; }
.viz-legend i, .viz-tooltip i { display: inline-block; width: 10px; height: 10px; border-radius: 2px;
                                margin-right: 0.35rem; vertical-align: -1px; }
.viz-frame { position: relative; }
svg { width: 100%; height: auto; display: block; cursor: crosshair; }
.viz-grid line { stroke: var(--surface-3); stroke-width: 1; }
.viz-axis text, .viz-end-labels text { font-size: 11px; fill: var(--muted); }
.viz-end-labels text { fill: var(--text); font-weight: 600; }
.viz-line { fill: none; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
.viz-dot { stroke: var(--viz-surface); stroke-width: 2; }
.viz-crosshair { stroke: var(--muted); stroke-width: 1; stroke-dasharray: 3 3; }
.viz-tooltip { position: absolute; top: 0; transform: translateX(12px); pointer-events: none;
               background: var(--surface); border: 1px solid var(--border); border-radius: 8px;
               box-shadow: var(--shadow); padding: 0.45rem 0.6rem; font-size: 0.78rem;
               display: flex; flex-direction: column; gap: 0.15rem; white-space: nowrap; color: var(--text); }
.viz-tooltip.flip { transform: translateX(calc(-100% - 12px)); }
.viz-tooltip b { margin-left: 0.3rem; }
</style>
