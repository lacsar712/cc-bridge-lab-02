"""骨签 bridge-02-停用走廊联拒 · 失败测乙：统计把停用装载影误标启用齐套。

口径（边甲）：簿面改看启用走廊集合——
- 总览统计必须当场拆开启用走廊与停用走廊的锁定口径，停用走廊的锁定不得计入启用侧；
- 走廊水位行要带得出停用指纹段（状态、启用/停用锁定口径、拒因）；
- 停用走廊的历史锁定仍可按走廊编号查回（不是列表隐藏，禁止影子/正式混读）。
"""
import uuid

import pytest

from app.services import 走廊 as 走廊服
from app.services import 统计 as 统计服
from app.services import 锁定 as 锁定服


async def _登录(client):
    res = await client.post("/api/login", json={"账号": "admin", "密码": "123456"})
    assert res.status == 200


def _新走廊编号() -> str:
    return "CR-OFFB-" + uuid.uuid4().hex[:8].upper()


def _哈希() -> str:
    return "0x" + uuid.uuid4().hex[:24]


async def _建启用走廊(client) -> str:
    编号 = _新走廊编号()
    res = await client.post("/api/corridors", json={
        "编号": 编号,
        "名称": "停用联拒乙",
        "源链": "ChainX",
        "目标链": "ChainY",
        "资产符号": "USDC",
        "超时小时": 24,
    })
    assert res.status == 200, await res.text()
    return 编号


@pytest.mark.asyncio
async def test_概览统计当场拆开启用停用锁定口径(app_client):
    client = await app_client()
    try:
        await _登录(client)
        编号 = await _建启用走廊(client)
        for i in range(2):
            r = await client.post("/api/locks/manual", json={
                "走廊编号": 编号,
                "源交易哈希": _哈希(),
                "金额": 10.0 + i,
                "锁定高度": 300100 + i,
            })
            assert r.status == 200, await r.text()
        await client.post("/api/corridors/status", json={"编号": 编号, "状态": "停用"})

        ov = await (await client.get("/api/overview")).json()
        g = ov["概览"]
        # 这两个口径当前不存在 → 红；修复后必须可当场读出
        assert "启用走廊锁定数" in g
        assert "停用走廊锁定数" in g
        assert g["停用走廊锁定数"] >= 2
        # 停用走廊的两条锁定绝不能再被标进启用侧齐套
        启用侧 = g["启用走廊锁定数"]
        assert 启用侧 == g.get("锁定总数", 启用侧) - g["停用走廊锁定数"]
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_走廊水位带停用指纹段与拒因(app_client):
    client = await app_client()
    try:
        await _登录(client)
        编号 = await _建启用走廊(client)
        r = await client.post("/api/locks/manual", json={
            "走廊编号": 编号,
            "源交易哈希": _哈希(),
            "金额": 8.0,
            "锁定高度": 300200,
        })
        assert r.status == 200, await r.text()
        await client.post("/api/corridors/status", json={"编号": 编号, "状态": "停用"})

        ov = await (await client.get("/api/overview")).json()
        row = next(x for x in ov["走廊水位"] if x["编号"] == 编号)
        assert row["状态"] == "停用"
        # 启用/停用指纹段必须能当场拆开，不得糊成一笔
        assert row["停用锁定数"] >= 1
        assert row["启用锁定数"] == 0
        assert "停用" in row["装载拒因"]
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_停用走廊历史锁定仍可查回不是列表隐藏(app_client):
    client = await app_client()
    try:
        await _登录(client)
        编号 = await _建启用走廊(client)
        r = await client.post("/api/locks/manual", json={
            "走廊编号": 编号,
            "源交易哈希": _哈希(),
            "金额": 5.5,
            "锁定高度": 300300,
        })
        锁号 = (await r.json())["编号"]
        await client.post("/api/corridors/status", json={"编号": 编号, "状态": "停用"})

        # 主表键与走廊键一致，停用后历史锁定仍可按走廊编号联查
        rows = 锁定服.列表(编号)
        assert [x["编号"] for x in rows] == [锁号]
        assert all(x["走廊编号"] == 编号 for x in rows)
        # 走廊名册仍含停用走廊且带拒因（不是从名册抹掉）
        名册 = 走廊服.列表(含停用=True)
        row = next(x for x in 名册 if x["编号"] == 编号)
        assert row["状态"] == "停用" and "停用" in row["装载拒因"]
        仅启用 = 走廊服.列表(含停用=False)
        assert all(x["状态"] == "启用" for x in 仅启用)
        assert not any(x["编号"] == 编号 for x in 仅启用)
        # 服务层同口径
        g = 统计服.概览()
        assert g["停用走廊锁定数"] >= 1
    finally:
        await client.close()
