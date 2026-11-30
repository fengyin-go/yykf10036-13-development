"""donation领域服务：捐赠单流转 + 批量派办编目（向档案归档出具编目派办联）。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store

# 编目派办联状态
DISPATCH_PENDING = "待领取"
DISPATCH_CLAIMED = "已领取"
DISPATCH_ARCHIVED = "已归档"
DISPATCH_RECALLED = "已退回"
# 有效联：占据派办名额，重复提交不再另发
DISPATCH_ACTIVE = (DISPATCH_PENDING, DISPATCH_CLAIMED, DISPATCH_ARCHIVED)
# 已完成接收、允许送编的捐赠状态
RECEIVED_STATUSES = ("已接收", "已公示")


def _dispatch_rows() -> list[dict[str, Any]]:
    return store.rows("catalog_dispatch")


def _batch_rows() -> list[dict[str, Any]]:
    return store.rows("catalog_batch")


def active_dispatch_for(donation_id: int) -> dict[str, Any] | None:
    """取该捐赠单当前有效的编目派办联（已退回作废的不算）。"""
    for row in reversed(_dispatch_rows()):
        if row.get("donation_id") == donation_id and row.get("status") in DISPATCH_ACTIVE:
            return row
    return None


class DonationService(BaseModuleService):
    MODULE = "donation"
    ENTITY = "捐赠单"
    OPERATION_TERM = "审核接收"
    LIST_FIELDS = ["捐赠方", "捐赠文物", "评估价值", "捐赠日期", "接收单位", "使用方向", "捐赠状态", "备注说明"]
    REQUIRED_FIELDS = ["捐赠方", "捐赠文物", "评估价值"]
    STATUS_ORDER = ["草稿", "待审核", "已接收", "已公示"]
    ACTION_RULES = {"审核接收": "已接收", "退回核实": "草稿", "公示记录": "已公示"}
    # 退回核实 = 来源材料需补核的异常件，重新接收后自动解除
    NEGATIVE_ACTIONS = ["退回核实"]

    def total_valuation(self) -> dict[str, Any]:
        rows = store.rows(self.MODULE)
        total = len(rows)
        received = sum(1 for row in rows if row.get("status") in ("已接收", "已公示"))
        total_value = sum(float(row.get("评估价值", 0)) for row in rows if row.get("status") in ("已接收", "已公示"))
        return {"total_donations": total, "received": received, "total_value": total_value}

    def donor_summary(self) -> dict[str, int]:
        rows = store.rows(self.MODULE)
        s: dict[str, int] = {}
        for row in rows:
            d = row.get("捐赠方", "未知")
            s[d] = s.get(d, 0) + 1
        return dict(sorted(s.items(), key=lambda kv: -kv[1]))

    # ------------------------------------------------------------------
    # 批量派办编目
    # ------------------------------------------------------------------
    def dispatch_catalog(self, entry_ids: list[int]) -> tuple[dict[str, Any] | None, str]:
        """为选中的捐赠单逐条出具编目派办联，一次提交为一个批次。

        幂等：同一件已有有效派办联（含已被领取）时跳过不另发；
        未完成接收的件逐条阻断并定位，不影响同批其他件。
        """
        ids = [int(eid) for eid in dict.fromkeys(entry_ids or [])]
        if not ids:
            return None, "未选择任何捐赠单，无法批量派办编目"
        batches = _batch_rows()
        batch_no = f"BCH-{len(batches) + 1:04d}"
        results: list[dict[str, Any]] = []
        created = skipped = blocked = 0
        for eid in ids:
            entry = store.find(self.MODULE, eid)
            if entry is None:
                results.append({"donation_id": eid, "ok": False, "blocked": True,
                                "message": f"捐赠单 {eid} 不存在或已归档"})
                blocked += 1
                continue
            name = entry.get("捐赠文物") or f"捐赠单{eid}"
            donor = entry.get("捐赠方") or "未知来源"
            status = entry.get("status", "")
            if status not in RECEIVED_STATUSES:
                results.append({"donation_id": eid, "ok": False, "blocked": True,
                                "message": f"「{name}」尚未完成接收（当前：{status}），需补核来源材料后再送编"})
                blocked += 1
                continue
            existing = active_dispatch_for(eid)
            if existing is not None:
                results.append({"donation_id": eid, "ok": True, "skipped": True,
                                "任务编号": existing["任务编号"],
                                "message": f"「{name}」已有编目派办联 {existing['任务编号']}（{existing['status']}），不再另发"})
                skipped += 1
                continue
            dispatches = _dispatch_rows()
            dispatch = {
                "id": max((int(d.get("id", 0)) for d in dispatches), default=0) + 1,
                "批次号": batch_no,
                "donation_id": eid,
                "捐赠方": donor,
                "捐赠文物": name,
                "archive_id": None,
                "status": DISPATCH_PENDING,
                "pending": True,
                "abnormal": False,
            }
            dispatch["任务编号"] = f"DSP-{dispatch['id']:04d}"
            dispatches.append(dispatch)
            results.append({"donation_id": eid, "ok": True, "任务编号": dispatch["任务编号"],
                            "message": f"已为「{name}」出具编目派办联 {dispatch['任务编号']}（来源：{donor}）"})
            created += 1
        batches.append({"id": len(batches) + 1, "批次号": batch_no,
                        "提交件数": len(ids), "新出具": created})
        message = f"批次 {batch_no}：新出具 {created} 张编目派办联，跳过 {skipped} 件，阻断 {blocked} 件"
        return {"batch_no": batch_no, "created": created, "skipped": skipped,
                "blocked": blocked, "results": results}, message

    def dispatch_board(self) -> dict[str, Any]:
        """捐赠待办板：逐件列出派办进度，标出缺派办联的件和需补核的来源。"""
        items: list[dict[str, Any]] = []
        for entry in store.rows(self.MODULE):
            dispatch = active_dispatch_for(int(entry.get("id", 0)))
            received = entry.get("status") in RECEIVED_STATUSES
            recheck = bool(entry.get("abnormal"))
            items.append({
                "donation_id": entry.get("id"),
                "捐赠方": entry.get("捐赠方", ""),
                "捐赠文物": entry.get("捐赠文物", ""),
                "捐赠状态": entry.get("status", ""),
                "任务编号": dispatch["任务编号"] if dispatch else None,
                "派办状态": dispatch["status"] if dispatch else "未派办",
                # 已接收未派办，或需补核导致联被撤回，都算缺一张有效派办联
                "缺派办联": dispatch is None and (received or recheck),
                "需补核": recheck,
            })
        missing = [item["捐赠文物"] for item in items if item["缺派办联"]]
        recheck = sorted({item["捐赠方"] for item in items if item["需补核"]})
        return {"items": items, "缺派办联": missing, "需补核来源": recheck}

    # ------------------------------------------------------------------
    # 动作流转（退回核实联动派办联，按件隔离）
    # ------------------------------------------------------------------
    def run_action(self, entry_id: int, action: str) -> tuple:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action == "审核接收":
            if float(entry.get("评估价值", 0)) <= 0:
                return None, "评估价值必须大于零才能接收"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        entry["status"] = target
        entry["pending"] = target != self.STATUS_ORDER[-1]
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        note = ""
        if action == "退回核实":
            note = self._recall_dispatches(entry)
        elif action == "审核接收":
            self._clear_dispatch_abnormal(entry)
        return entry, f"{self.ENTITY}已{action}{note}"

    def _recall_dispatches(self, entry: dict[str, Any]) -> str:
        """退回核实只影响本件的派办联：未领取的撤回作废，已领取的保留并标异常。"""
        notes: list[str] = []
        for row in _dispatch_rows():
            if row.get("donation_id") != entry.get("id"):
                continue
            if row.get("status") == DISPATCH_PENDING:
                row["status"] = DISPATCH_RECALLED
                row["pending"] = False
                notes.append(f"编目派办联 {row['任务编号']} 已撤回")
            elif row.get("status") == DISPATCH_CLAIMED:
                row["abnormal"] = True
                notes.append(f"编目派办联 {row['任务编号']} 已被档案领取，保留待补核")
        return "；" + "；".join(notes) if notes else ""

    def _clear_dispatch_abnormal(self, entry: dict[str, Any]) -> None:
        """重新接收 = 来源补核完成，清除本件派办联的异常标记。"""
        for row in _dispatch_rows():
            if row.get("donation_id") == entry.get("id"):
                row["abnormal"] = False
