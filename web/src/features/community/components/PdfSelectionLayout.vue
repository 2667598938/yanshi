<script setup>
import { computed } from 'vue'

const props = defineProps({
  pdf: { type: Object, required: true },
  range: { type: Object, required: true },
})

const regions = computed(() => {
  const { layouts, pages } = props.pdf
  if (!layouts) return []
  const intersects = (item) =>
    Math.max(item.start, props.range.start) < Math.min(item.end, props.range.end)
  return pages.filter(intersects).map(({ page }) => {
    const layout = layouts[page]
    let first = 0,
      last = 0
    const lines = (layout?.lines || []).map((line, i) => {
      const selected = intersects(line)
      if (selected) {
        if (!first) first = i + 1
        last = i + 1
      }
      return { ...line, selected }
    })
    // 行号始终按提取顺序。重叠的行框中，选中的行最后绘制。
    lines.sort((a, b) => Number(a.selected) - Number(b.selected))
    return { page, lines, first, last, aspect: layout?.aspect }
  })
})
</script>

<template>
  <section v-if="regions.length" aria-label="PDF 选区版面">
    <p>蓝色标出选区所在行，行号按文字提取顺序计算。</p>
    <div class="pages" tabindex="0">
      <figure v-for="region in regions" :key="region.page">
        <figcaption>
          第 {{ region.page }} 页
          <template v-if="region.first">
            · 第 {{ region.first
            }}<template v-if="region.last !== region.first"> 至 {{ region.last }}</template> 行
          </template>
          <template v-else> · 仅页码</template>
        </figcaption>
        <svg
          v-if="region.first"
          aria-hidden="true"
          viewBox="0 0 10000 10000"
          preserveAspectRatio="none"
          :style="{ aspectRatio: region.aspect, width: Math.min(152, 188 * region.aspect) + 'px' }"
        >
          <rect
            v-for="line in region.lines"
            :key="line.start"
            :class="{ selected: line.selected }"
            :x="line.box[0]"
            :y="line.box[1]"
            :width="line.box[2] - line.box[0]"
            :height="line.box[3] - line.box[1]"
          />
        </svg>
      </figure>
    </div>
  </section>
</template>

<style scoped>
section {
  min-width: 0;
}
p {
  margin: 0 0 8px;
}
.pages {
  display: flex;
  gap: 14px;
  overflow-x: auto;
  padding-bottom: 6px;
}
figure {
  margin: 0;
  flex: none;
}
figcaption {
  font-size: 0.875rem;
  margin-bottom: 6px;
}
svg {
  display: block;
  background: white;
  border: 1px solid #a5b1c1;
  border-radius: 3px;
}
rect {
  fill: #ced8e3;
}
.selected {
  fill: #175ecb;
  stroke: #175ecb;
  stroke-width: 32;
}
</style>
