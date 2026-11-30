<template>
  <section class="dispatch-panel" data-testid="dispatch-board">
    <h3 class="panel-title">编目派办待办</h3>
    <p class="panel-summary">
      <span v-if="board.缺派办联.length" class="warn-text" data-testid="missing-list">
        缺派办联：{{ board.缺派办联.join('、') }}
      </span>
      <span v-else>已接收件均已出具编目派办联</span>
      <span v-if="board.需补核来源.length" class="warn-text" data-testid="recheck-list">
        ；需补核来源：{{ board.需补核来源.join('、') }}
      </span>
    </p>
    <table class="data-table">
      <thead>
        <tr>
          <th>捐赠文物</th>
          <th>捐赠来源</th>
          <th>捐赠状态</th>
          <th>派办状态</th>
          <th>任务编号</th>
          <th>需补核</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="item in board.items" :key="item.donation_id" :data-testid="`board-${item.donation_id}`">
          <td>{{ item.捐赠文物 }}</td>
          <td>{{ item.捐赠方 }}</td>
          <td>{{ item.捐赠状态 }}</td>
          <td>{{ item.派办状态 }}</td>
          <td>{{ item.任务编号 ?? '—' }}</td>
          <td>
            <span v-if="item.需补核" class="warn-text">需补核</span>
            <span v-else>—</span>
          </td>
        </tr>
        <tr v-if="!board.items.length">
          <td colspan="6" class="empty-state">暂无捐赠记录</td>
        </tr>
      </tbody>
    </table>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { loadDispatchBoard } from '@/api/backend-service'
import type { DispatchBoard } from '@/data/types'

const board = ref<DispatchBoard>({ items: [], 缺派办联: [], 需补核来源: [] })

async function reload() {
  board.value = await loadDispatchBoard()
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
.panel-summary {
  margin: 0 0 8px;
  font-size: 12px;
  color: var(--muted);
}
.warn-text {
  color: #b42318;
}
</style>
