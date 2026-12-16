<template>
  <div ref="container" class="echart-box" :style="{ height: height }"></div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import * as echarts from "echarts/core";
import { BarChart, CustomChart, LineChart, ScatterChart } from "echarts/charts";
import {
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  MarkPointComponent,
  TooltipComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";

echarts.use([
  LineChart,
  BarChart,
  ScatterChart,
  CustomChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  MarkLineComponent,
  MarkPointComponent,
  CanvasRenderer,
]);

const props = defineProps({
  option: { type: Object, required: true },
  height: { type: String, default: "360px" },
});

const emit = defineEmits(["chart-click"]);

const container = ref(null);
let chart = null;
let ro = null;

function mountChart() {
  if (!container.value) return;
  chart = echarts.init(container.value, null, { renderer: "canvas" });
  chart.setOption(props.option, true);
  chart.on("click", (params) => emit("chart-click", params));
  ro = new ResizeObserver(() => {
    if (chart) chart.resize();
  });
  ro.observe(container.value);
}

watch(
  () => props.option,
  (next) => {
    if (chart && next) {
      chart.setOption(next, { notMerge: true });
    }
  },
  { deep: true }
);

onMounted(mountChart);

onBeforeUnmount(() => {
  if (ro) ro.disconnect();
  if (chart) {
    chart.dispose();
    chart = null;
  }
});
</script>

<style scoped>
.echart-box {
  width: 100%;
  min-height: 220px;
}
</style>
