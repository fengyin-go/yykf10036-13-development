"""捐赠记录批量派办编目 ↔ 档案归档联动测试。

验收剧本：同批甲乙 → 甲被领取 → 退回乙并重提整批 →
核对甲的任务编号、乙是否需补核、档案审核可办范围。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.seed import SEED_ROWS
from app.store import store

client = TestClient(app)

JIA = 4  # 成套印章·印章甲（seed，已接收）
YI = 5   # 成套印章·印章乙（seed，已接收）


@pytest.fixture(autouse=True)
def fresh_store():
    """每个用例前把内存仓库重置回种子数据，派办联/批次表清空。"""
    store._tables = {name: [dict(row) for row in rows] for name, rows in SEED_ROWS.items()}
    yield


def dispatch(ids: list[int]) -> dict:
    resp = client.post("/api/cross/donation/dispatch-catalog", json={"ids": ids})
    assert resp.status_code == 200
    return resp.json()


def action(module: str, entry_id: int, act: str) -> dict:
    resp = client.post(f"/api/{module}/{entry_id}/actions", json={"action": act})
    assert resp.status_code == 200
    return resp.json()


def board() -> dict:
    return client.get("/api/cross/donation/dispatch-board").json()


def board_item(result: dict, donation_id: int) -> dict:
    return next(item for item in result["items"] if item["donation_id"] == donation_id)


def test_batch_dispatch_creates_slips_per_item_with_real_source():
    """同批甲乙一次提交：逐条出联、指向实际捐赠来源、同批次号。"""
    result = dispatch([JIA, YI])
    assert result["ok"] and result["created"] == 2 and result["blocked"] == 0
    by_id = {item["donation_id"]: item for item in result["results"]}
    assert by_id[JIA]["任务编号"] != by_id[YI]["任务编号"]
    assert "王氏家族" in by_id[JIA]["message"]
    assert "王氏家族" in by_id[YI]["message"]
    pending = client.get("/api/cross/archive/pending-dispatches").json()["items"]
    assert len(pending) == 2
    assert {row["批次号"] for row in pending} == {result["batch_no"]}
    assert {row["捐赠方"] for row in pending} == {"王氏家族"}


def test_resubmit_same_batch_only_fills_missing():
    """重复提交同一批次：已有联的跳过不另发，任务编号保持不变。"""
    first = dispatch([JIA, YI])
    jia_no = next(r["任务编号"] for r in first["results"] if r["donation_id"] == JIA)
    again = dispatch([JIA, YI])
    assert again["created"] == 0 and again["skipped"] == 2 and again["blocked"] == 0
    jia_again = next(r for r in again["results"] if r["donation_id"] == JIA)
    assert jia_again["任务编号"] == jia_no
    assert "不再另发" in jia_again["message"]
    # 整批只写了两张联
    assert len(store.rows("catalog_dispatch")) == 2


def test_unreceived_and_unknown_entries_blocked_per_item():
    """未完成接收/不存在的件逐条阻断并定位，且不允许空提交。"""
    result = dispatch([1, 999])  # 1 是草稿，999 不存在
    assert result["created"] == 0 and result["blocked"] == 2
    draft = next(r for r in result["results"] if r["donation_id"] == 1)
    assert "尚未完成接收" in draft["message"]
    unknown = next(r for r in result["results"] if r["donation_id"] == 999)
    assert "999" in unknown["message"]
    empty = dispatch([])
    assert empty["ok"] is False
    assert store.rows("catalog_dispatch") == []


def test_full_scenario_claim_recall_and_resubmit():
    """验收剧本：甲先领取，退回乙再重提整批，核对三方结果。"""
    # 1) 同批派办甲乙
    first = dispatch([JIA, YI])
    jia_no = next(r["任务编号"] for r in first["results"] if r["donation_id"] == JIA)
    yi_no = next(r["任务编号"] for r in first["results"] if r["donation_id"] == YI)

    # 2) 馆方领取甲件任务
    pending = client.get("/api/cross/archive/pending-dispatches").json()["items"]
    jia_dispatch = next(row for row in pending if row["任务编号"] == jia_no)
    claim = client.post(f"/api/cross/archive/claim-dispatch/{jia_dispatch['id']}").json()
    assert claim["ok"], claim["message"]
    jia_archive = claim["archive"]
    assert jia_archive["关联文物"] == "成套印章·印章甲"
    assert jia_archive["status"] == "草稿"
    # 已被领取的不能重复领取、也不能被重提另发一张
    reclaim = client.post(f"/api/cross/archive/claim-dispatch/{jia_dispatch['id']}").json()
    assert reclaim["ok"] is False and "不能重复领取" in reclaim["message"]

    # 3) 甲不能从领取直接跳级到审核归档，须先完成编制
    jump = action("archive_doc", jia_archive["id"], "审核归档")
    assert jump["ok"] is False and "不能从领取直接跳级到审核归档" in jump["message"]
    assert action("archive_doc", jia_archive["id"], "完成编制")["ok"] is True
    archived = action("archive_doc", jia_archive["id"], "审核归档")
    assert archived["ok"] is True and jia_no in archived["message"]

    # 4) 捐赠人补报：乙权属材料有误，退回核实（乙的待办签认尚未返回）
    recalled = action("donation", YI, "退回核实")
    assert recalled["ok"] is True
    assert recalled["entry"]["status"] == "草稿"
    assert yi_no in recalled["message"] and "已撤回" in recalled["message"]

    # 5) 退回乙不中断甲：甲的联与档案保持已归档
    jia_row = store.find("donation", JIA)
    assert jia_row["status"] == "已接收" and not jia_row["abnormal"]
    jia_dispatch_row = next(d for d in store.rows("catalog_dispatch") if d["任务编号"] == jia_no)
    assert jia_dispatch_row["status"] == "已归档"
    assert store.find("archive_doc", jia_archive["id"])["status"] == "已归档"

    # 6) 送编与退回相遇：重提整批，甲跳过且任务编号不变，乙被阻断并定位
    again = dispatch([JIA, YI])
    assert again["created"] == 0 and again["skipped"] == 1 and again["blocked"] == 1
    jia_again = next(r for r in again["results"] if r["donation_id"] == JIA)
    assert jia_again["任务编号"] == jia_no and "不再另发" in jia_again["message"]
    yi_again = next(r for r in again["results"] if r["donation_id"] == YI)
    assert "印章乙" in yi_again["message"] and "尚未完成接收" in yi_again["message"]
    assert len(store.rows("catalog_dispatch")) == 2  # 没有为乙另发新联

    # 7) 捐赠待办同步：乙需补核且缺派办联，甲任务编号可查
    panel = board()
    yi_item = board_item(panel, YI)
    assert yi_item["需补核"] is True and yi_item["缺派办联"] is True
    jia_item = board_item(panel, JIA)
    assert jia_item["任务编号"] == jia_no and jia_item["派办状态"] == "已归档"
    assert "成套印章·印章乙" in panel["缺派办联"]
    assert "王氏家族" in panel["需补核来源"]

    # 8) 档案审核可办范围：乙没有可办档案，甲已办结
    archives = client.get("/api/archive_doc?size=200").json()["items"]
    yi_archives = [a for a in archives if a.get("donation_id") == YI]
    assert yi_archives == []


def test_claimed_then_recalled_blocks_archive_until_recheck():
    """已领取后捐赠被退回：联保留待补核，审核归档被阻断并定位到件。"""
    dispatch([YI])
    yi_dispatch = client.get("/api/cross/archive/pending-dispatches").json()["items"][0]
    claim = client.post(f"/api/cross/archive/claim-dispatch/{yi_dispatch['id']}").json()
    archive_id = claim["archive"]["id"]
    assert action("archive_doc", archive_id, "完成编制")["ok"] is True

    recalled = action("donation", YI, "退回核实")
    assert "保留待补核" in recalled["message"]
    blocked = action("archive_doc", archive_id, "审核归档")
    assert blocked["ok"] is False
    assert "印章乙" in blocked["message"] and "尚未完成接收" in blocked["message"]

    # 补核完成重新接收后，阻断解除，可正常归档
    assert action("donation", YI, "审核接收")["ok"] is True
    dispatch_row = store.rows("catalog_dispatch")[0]
    assert dispatch_row["abnormal"] is False
    done = action("archive_doc", archive_id, "审核归档")
    assert done["ok"] is True


def test_recalled_item_rejoins_batch_after_recheck():
    """乙补核重新接收后，再提整批只为乙补一张新联，甲仍不动。"""
    first = dispatch([JIA, YI])
    jia_no = next(r["任务编号"] for r in first["results"] if r["donation_id"] == JIA)
    action("donation", YI, "退回核实")
    action("donation", YI, "审核接收")
    again = dispatch([JIA, YI])
    assert again["created"] == 1 and again["skipped"] == 1
    yi_new = next(r for r in again["results"] if r["donation_id"] == YI)
    assert yi_new["ok"] and "任务编号" in yi_new
    jia_again = next(r for r in again["results"] if r["donation_id"] == JIA)
    assert jia_again["任务编号"] == jia_no
    panel = board()
    yi_item = board_item(panel, YI)
    assert yi_item["需补核"] is False and yi_item["缺派办联"] is False
    assert "王氏家族" not in panel["需补核来源"]
