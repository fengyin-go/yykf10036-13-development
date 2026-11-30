<template>
  <section class="dispatch-panel" data-testid="pending-dispatches">
    <h3 class="panel-title">待领取的编目派办联</h3>
    <table class="data-table">
      <thead>
        <tr>
          <th>任务编号</th>
          <th>批次号</th>
          <th>捐赠文物</th>
          <th>捐赠来源</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="slip in slips" :key="slip.id" :data-testid="`slip-${slip.id}`">
          <td>{{ slip.任务编号 }}</td>
          <td>{{ slip.批次号 }}</td>
          <td>{{ slip.捐赠文物 }}</td>
          <td>{{ slip.捐赠方 }}</td>
          <td>
            <button
              class="link"
              type="button"
              :data-testid="`claim-${slip.id}`"
              @click="claim(slip)"
            >
              领取
            </button>
          </td>
        </tr>
        <tr v-if="!slips.length">
          <td colspan="5" class="empty-state">暂无待领取的编目派办联</td>
        </tr>
      </tbody>
    </table>
    <p v-if="message" class="panel-message" data-testid="claim-message">{{ message }}</p>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { claimDispatch, loadPendingDispatches } from '@/api/backend-service'
import type { DispatchSlip } from '@/data/types'

const emit = defineEmits<{ changed: [] }>()
const slips = ref<DispatchSlip[]>([])
const message = ref('')

async function reload() {
  slips.value = await loadPendingDispatches()
}

async function claim(slip: DispatchSlip) {
  message.value = ''
  try {
    const result = await claimDispatch(slip.id)
    message.value = result.message
    if (result.ok) {
      await reload()
      emit('changed')
    }
  } catch (error) {
    message.value = error instanceof Error ? error.message : '领取失败'
  }
}

onMounted(reload)
defineExpose({ reload })
</script>

<style scoped>
.dispatch-panel {
  margin-bottom: 12px;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 12px;
}
.panel-title {
  margin: 0 0 8px;
  font-size: 14px;
}
.panel-message {
  margin: 8px 0 0;
  font-size: 12px;
  color: var(--muted);
}
</style>
