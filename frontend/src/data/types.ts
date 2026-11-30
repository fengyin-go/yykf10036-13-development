/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

/** 编目派办联：捐赠记录批量派办后由档案归档领取的任务单。 */
export type DispatchSlip = {
  id: number
  任务编号: string
  批次号: string
  donation_id: number
  捐赠方: string
  捐赠文物: string
  status: string
  archive_id: number | null
}

export type DispatchResultItem = {
  donation_id: number
  ok: boolean
  skipped?: boolean
  blocked?: boolean
  任务编号?: string
  message: string
}

export type DispatchBatchResult = {
  ok: boolean
  message: string
  batch_no?: string
  created?: number
  skipped?: number
  blocked?: number
  results?: DispatchResultItem[]
}

export type DispatchBoardRow = {
  donation_id: number
  捐赠方: string
  捐赠文物: string
  捐赠状态: string
  任务编号: string | null
  派办状态: string
  缺派办联: boolean
  需补核: boolean
}

export type DispatchBoard = {
  items: DispatchBoardRow[]
  缺派办联: string[]
  需补核来源: string[]
}

export type ClaimResult = {
  ok: boolean
  message: string
  dispatch?: DispatchSlip
  archive?: EntryRow
}
