"""archive_doc领域服务：档案流转 + 据编目派办联领取、编制、审核归档。"""
from __future__ import annotations

import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.services.donation import DISPATCH_CLAIMED, DISPATCH_PENDING, DISPATCH_RECALLED, RECEIVED_STATUSES
from app.store import store


def _dispatch_rows() -> list[dict[str, Any]]:
    return store.rows("catalog_dispatch")


class ArchiveDocService(BaseModuleService):
    MODULE = "archive_doc"
    ENTITY = "档案"
    OPERATION_TERM = "审核归档"
    LIST_FIELDS = ["档案编号", "档案类型", "关联文物", "编制日期", "保存期限", "归档人员", "档案状态", "备注说明"]
    REQUIRED_FIELDS = ["档案编号", "档案类型", "关联文物"]
    STATUS_ORDER = ["草稿", "待审核", "已归档", "已调阅"]
    ACTION_RULES = {"完成编制": "待审核", "审核归档": "已归档", "退回补充": "草稿", "办理调阅": "已调阅"}
    NEGATIVE_ACTIONS = []

    def type_breakdown(self) -> dict[str, int]:
        rows = store.rows(self.MODULE)
        bd: dict[str, int] = {}
        for row in rows:
            t = row.get("档案类型", "未分类")
            bd[t] = bd.get(t, 0) + 1
        return dict(sorted(bd.items(), key=lambda kv: -kv[1]))

    def get_by_relic(self, relic_name: str) -> list[dict[str, Any]]:
        rows = store.rows(self.MODULE)
        return [row for row in rows if row.get("关联文物") == relic_name]

    def check_retention_expired(self) -> list[dict[str, Any]]:
        rows = store.rows(self.MODULE)
        expired = []
        for row in rows:
            if row.get("status") == "已归档":
                expired.append({"id": row["id"], "archive_no": row.get("档案编号"), "retention": str(row.get("保存期限", ""))})
        return expired

    # ------------------------------------------------------------------
    # 编目派办联：待领取列表与领取
    # ------------------------------------------------------------------
    def pending_dispatches(self) -> list[dict[str, Any]]:
        """待领取的编目派办联（签认未返回的也在这里等）。"""
        return [dict(row) for row in _dispatch_rows() if row.get("status") == DISPATCH_PENDING]

    def claim_dispatch(self, dispatch_id: int) -> tuple[dict[str, Any] | None, str]:
        """领取编目派办联：生成对应档案草稿进入编制环节，联号同步回捐赠待办。"""
        dispatch = None
        for row in _dispatch_rows():
            if int(row.get("id", 0)) == dispatch_id:
                dispatch = row
                break
        if dispatch is None:
            return None, f"编目派办联 {dispatch_id} 不存在"
        if dispatch.get("status") != DISPATCH_PENDING:
            return None, f"编目派办联 {dispatch['任务编号']} 当前为{dispatch.get('status')}，不能重复领取"
        donation = store.find("donation", int(dispatch.get("donation_id", 0)))
        if donation is None or donation.get("status") not in RECEIVED_STATUSES:
            name = dispatch.get("捐赠文物", "")
            return None, f"「{name}」的捐赠单尚未完成接收，不能领取编目派办联 {dispatch['任务编号']}"
        rows = store.rows(self.MODULE)
        archive = {
            "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
            "档案编号": f"ARCH-D{dispatch['id']:04d}",
            "档案类型": "捐赠编目",
            "关联文物": dispatch.get("捐赠文物", ""),
            "编制日期": datetime.date.today().isoformat(),
            "保存期限": "长期",
            "归档人员": "",
            "档案状态": "编制中",
            "备注说明": f"编目派办联 {dispatch['任务编号']}，来源捐赠单#{dispatch['donation_id']}（{dispatch.get('捐赠方', '')}）",
            "status": "草稿",
            "pending": True,
            "abnormal": False,
            "dispatch_id": dispatch["id"],
            "donation_id": dispatch["donation_id"],
        }
        rows.append(archive)
        dispatch["status"] = DISPATCH_CLAIMED
        dispatch["archive_id"] = archive["id"]
        message = f"已领取编目派办联 {dispatch['任务编号']}，生成档案 {archive['档案编号']} 进入编制"
        return {"dispatch": dict(dispatch), "archive": archive}, message

    # ------------------------------------------------------------------
    # 动作流转
    # ------------------------------------------------------------------
    def run_action(self, entry_id: int, action: str) -> tuple:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action == "完成编制":
            if entry.get("status") != "草稿":
                return None, f"档案 {entry.get('档案编号')} 当前为{entry.get('status')}，仅草稿可提交编制"
        if action == "审核归档":
            if entry.get("dispatch_id"):
                ok, message = self._check_dispatch_archivable(entry)
                if not ok:
                    return None, message
            else:
                relic = entry.get("关联文物", "")
                reg_rows = store.rows("relic_registry")
                if not any(r.get("文物名称") == relic for r in reg_rows):
                    return None, f"关联文物「{relic}」在文物登记中不存在请先登记文物"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        entry["status"] = target
        entry["pending"] = target != self.STATUS_ORDER[-1]
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        note = ""
        if action == "审核归档" and entry.get("dispatch_id"):
            note = self._mark_dispatch_archived(entry)
        return entry, f"{self.ENTITY}已{action}{note}"

    def _check_dispatch_archivable(self, entry: dict[str, Any]) -> tuple[bool, str]:
        """派办档案归档前两道闸：编制环节不能跳级；来源捐赠单必须已完成接收。"""
        no = entry.get("档案编号")
        if entry.get("status") != "待审核":
            return False, f"档案 {no} 尚未完成编制，不能从领取直接跳级到审核归档"
        dispatch = None
        for row in _dispatch_rows():
            if int(row.get("id", 0)) == int(entry.get("dispatch_id", 0)):
                dispatch = row
                break
        if dispatch is None or dispatch.get("status") == DISPATCH_RECALLED:
            return False, f"档案 {no} 对应的编目派办联已撤回，不能审核归档"
        donation = store.find("donation", int(dispatch.get("donation_id", 0)))
        if donation is None or donation.get("status") not in RECEIVED_STATUSES:
            name = dispatch.get("捐赠文物", "")
            current = donation.get("status", "缺失") if donation else "缺失"
            return False, (f"捐赠单#{dispatch.get('donation_id')}「{name}」尚未完成接收（当前：{current}），"
                           f"需补核来源材料，档案 {no} 暂不能审核归档")
        return True, ""

    def _mark_dispatch_archived(self, entry: dict[str, Any]) -> str:
        for row in _dispatch_rows():
            if int(row.get("id", 0)) == int(entry.get("dispatch_id", 0)):
                row["status"] = "已归档"
                row["pending"] = False
                return f"，编目派办联 {row['任务编号']} 办结"
        return ""
