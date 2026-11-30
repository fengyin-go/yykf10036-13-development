import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  ClaimResult,
  DispatchBatchResult,
  DispatchBoard,
  DispatchSlip,
  EntryRow,
  OverviewResult,
  PageResult,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

/** 捐赠记录：批量派办编目，一次提交选中的捐赠单 id。 */
export async function dispatchCatalog(ids: number[]): Promise<DispatchBatchResult> {
  const response = await request('/api/cross/donation/dispatch-catalog', {
    method: 'POST',
    body: JSON.stringify({ ids }),
  })
  return await response.json()
}

/** 捐赠记录：待办板（逐件派办进度、缺件、需补核来源）。 */
export async function loadDispatchBoard(): Promise<DispatchBoard> {
  const response = await request('/api/cross/donation/dispatch-board')
  if (!response.ok) throw new Error('捐赠待办读取失败')
  return await response.json()
}

/** 档案归档：待领取的编目派办联。 */
export async function loadPendingDispatches(): Promise<DispatchSlip[]> {
  const response = await request('/api/cross/archive/pending-dispatches')
  if (!response.ok) throw new Error('待领取派办联读取失败')
  const payload = await response.json()
  return payload.items as DispatchSlip[]
}

/** 档案归档：领取编目派办联，生成档案进入编制。 */
export async function claimDispatch(dispatchId: number): Promise<ClaimResult> {
  const response = await request(`/api/cross/archive/claim-dispatch/${dispatchId}`, {
    method: 'POST',
  })
  return await response.json()
}
