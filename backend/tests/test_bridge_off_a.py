"""骨签 bridge-02-停用走廊联拒 · 失败测甲：停用走廊仍装载成功。

口径（边甲·切流账册硬拒）：
- 停用走廊的两个写口（手工装载 / 夹具装载）都必须联拒，拒因带得出走廊编号；
- 拒载时锁定收据与装载批一行都不落，不得靠前端下拉隐藏充数；
- 装载线程读到陈旧「启用」指纹后、落库前走廊被改停用，仍须拒（TOCTOU）。
"""
import threading
import uuid

import pytest

from app.services import 走廊 as 走廊服
from app.services import 锁定 as 锁定服


async def _登录(client):
    res = await client.post("/api/login", json={"账号": "admin", "密码": "123456"})
    assert res.status == 200


def _新走廊编号() -> str:
    return "CR-OFFA-" + uuid.uuid4().hex[:8].upper()


def _新哈希() -> str:
    return "0x" + uuid.uuid4().hex[:20]


async def _建启用走廊(client) -> str:
    编号 = _新走廊编号()
    res = await client.post("/api/corridors", json={
        "编号": 编号,
        "名称": "停用联拒甲",
        "源链": "ChainA",
        "目标链": "ChainB",
        "资产符号": "USDC",
        "超时小时": 24,
    })
    assert res.status == 200, await res.text()
    return 编号


def _写入门(monkeypatch):
    """让装载线程在申请写连接（进入权威事务）前停住，等主线程改停用提交后再放行。

    预读在事务外完成、拿到的是陈旧「启用」指纹；门闩卡在写连接申请处，
    复现「指纹陈旧 + 写口晚到」，权威状态复核必须在写事务内把它拦下来。
    """
    进门 = threading.Event()
    放行 = threading.Event()
    原连接 = 锁定服.立即写连接

    def 门连接(*a, **kw):
        进门.set()
        放行.wait(5)
        return 原连接(*a, **kw)

    monkeypatch.setattr(锁定服, "立即写连接", 门连接)
    return 进门, 放行


@pytest.mark.asyncio
async def test_停用走廊手工装载被联拒并留拒因(app_client):
    client = await app_client()
    try:
        await _登录(client)
        编号 = await _建启用走廊(client)
        r = await client.post("/api/corridors/status", json={"编号": 编号, "状态": "停用"})
        assert r.status == 200, await r.text()

        批前 = {b["编号"] for b in 锁定服.装载批列表()}
        r = await client.post("/api/locks/manual", json={
            "走廊编号": 编号,
            "源交易哈希": _新哈希(),
            "金额": 12.5,
            "锁定高度": 200101,
        })
        assert r.status == 400, await r.text()
        错 = (await r.json())["错误"]
        assert 编号 in 错 and "停用" in 错 and "装载" in 错
        # 主表与边表都不得落行
        assert 锁定服.列表(编号) == []
        assert {b["编号"] for b in 锁定服.装载批列表()} == 批前
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_停用走廊夹具装载被联拒(app_client):
    client = await app_client()
    try:
        await _登录(client)
        编号 = await _建启用走廊(client)
        r = await client.post("/api/corridors/status", json={"编号": 编号, "状态": "停用"})
        assert r.status == 200, await r.text()

        批前 = {b["编号"] for b in 锁定服.装载批列表()}
        r = await client.post("/api/locks/fixture", json={
            "走廊编号": 编号,
            "夹具名": "锁定样例_正常.json",
        })
        assert r.status == 400, await r.text()
        错 = (await r.json())["错误"]
        assert 编号 in 错 and "停用" in 错 and "装载" in 错
        assert 锁定服.列表(编号) == []
        assert {b["编号"] for b in 锁定服.装载批列表()} == 批前
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_陈旧启用指纹手工装载仍须拒(app_client, monkeypatch):
    client = await app_client()
    try:
        await _登录(client)
        编号 = await _建启用走廊(client)
        进门, 放行 = _写入门(monkeypatch)
        哈希 = _新哈希()
        结果: dict = {}

        def 装载():
            try:
                锁定服.手工装载({
                    "走廊编号": 编号,
                    "源交易哈希": 哈希,
                    "金额": 12.5,
                    "锁定高度": 200101,
                })
                结果["成"] = True
            except Exception as exc:  # noqa: BLE001
                结果["错"] = str(exc)

        t = threading.Thread(target=装载)
        t.start()
        assert 进门.wait(2), "装载线程未停在状态读取处"
        # 装载线程手持陈旧「启用」指纹期间，走廊正式改停用并提交
        assert 走廊服.改状态(编号, "停用")["状态"] == "停用"
        放行.set()
        t.join()

        assert "成" not in 结果, f"停用走廊仍被静默装进锁定：{结果}"
        assert 编号 in 结果["错"] and "停用" in 结果["错"]
        assert 锁定服.列表(编号) == []
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_陈旧启用指纹夹具装载仍须拒(app_client, monkeypatch):
    client = await app_client()
    try:
        await _登录(client)
        编号 = await _建启用走廊(client)
        进门, 放行 = _写入门(monkeypatch)
        结果: dict = {}

        def 装载():
            try:
                锁定服.从夹具装载(编号, "锁定样例_正常.json")
                结果["成"] = True
            except Exception as exc:  # noqa: BLE001
                结果["错"] = str(exc)

        t = threading.Thread(target=装载)
        t.start()
        assert 进门.wait(2), "装载线程未停在状态读取处"
        assert 走廊服.改状态(编号, "停用")["状态"] == "停用"
        放行.set()
        t.join()

        assert "成" not in 结果, f"停用走廊仍被夹具静默装进：{结果}"
        assert 编号 in 结果["错"] and "停用" in 结果["错"]
        assert 锁定服.列表(编号) == []
        assert not [b for b in 锁定服.装载批列表() if b["走廊编号"] == 编号]
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_走廊重新启用后装载恢复(app_client):
    client = await app_client()
    try:
        await _登录(client)
        编号 = await _建启用走廊(client)
        await client.post("/api/corridors/status", json={"编号": 编号, "状态": "停用"})
        await client.post("/api/corridors/status", json={"编号": 编号, "状态": "启用"})
        r = await client.post("/api/locks/manual", json={
            "走廊编号": 编号,
            "源交易哈希": _新哈希(),
            "金额": 3.0,
            "锁定高度": 200202,
        })
        assert r.status == 200, await r.text()
        assert len(锁定服.列表(编号)) == 1
    finally:
        await client.close()
