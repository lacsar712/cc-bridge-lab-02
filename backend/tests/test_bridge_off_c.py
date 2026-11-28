"""骨签 bridge-02-停用走廊联拒 · 失败测丙：改停用与装载并发双成功。

口径（边甲）：停用与装载并打时，写口必须在同一写事务内拿到权威走廊状态位，
晚于停用提交的装载事务整笔回滚，禁止静默装进停用走廊；不同走廊的批次各写各的，
不得互相覆盖。门闩设在装载方申请写连接之前（此时不持写锁），停用方可先提交。
"""
import threading
import uuid

import pytest

from app.services import 走廊 as 走廊服
from app.services import 锁定 as 锁定服


async def _登录(client):
    res = await client.post("/api/login", json={"账号": "admin", "密码": "123456"})
    assert res.status == 200


def _新走廊编号(标: str) -> str:
    return f"CR-OFFC-{标}-" + uuid.uuid4().hex[:6].upper()


def _新哈希() -> str:
    return "0x" + uuid.uuid4().hex[:24]


async def _建启用走廊(client, 标: str) -> str:
    编号 = _新走廊编号(标)
    res = await client.post("/api/corridors", json={
        "编号": 编号,
        "名称": "停用联拒丙" + 标,
        "源链": "ChainP",
        "目标链": "ChainQ",
        "资产符号": "USDC",
        "超时小时": 24,
    })
    assert res.status == 200, await res.text()
    return 编号


def _写入门(monkeypatch):
    """装载线程在申请写连接前停住（不持任何写锁），等停用提交后放行。"""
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
async def test_并发手工装载撞上停用提交必须回滚(app_client, monkeypatch):
    client = await app_client()
    try:
        await _登录(client)
        编号 = await _建启用走廊(client, "M")
        进门, 放行 = _写入门(monkeypatch)
        哈希 = _新哈希()
        结果: dict = {}

        def 装载():
            try:
                锁定服.手工装载({
                    "走廊编号": 编号,
                    "源交易哈希": 哈希,
                    "金额": 12.5,
                    "锁定高度": 400101,
                })
                结果["成"] = True
            except Exception as exc:  # noqa: BLE001
                结果["错"] = str(exc)

        t = threading.Thread(target=装载)
        t.start()
        try:
            assert 进门.wait(2), "装载线程未停在写连接申请处"
            # 会话 B：停用在装载拿到写连接之前正式提交
            assert 走廊服.改状态(编号, "停用")["状态"] == "停用"
        finally:
            放行.set()
            t.join(5)

        assert not t.is_alive(), "装载线程未退出"
        assert "成" not in 结果, f"停用与装载并发双成功，静默装进停用走廊：{结果}"
        assert 编号 in 结果["错"] and "停用" in 结果["错"]
        assert 锁定服.列表(编号) == []
        assert not [b for b in 锁定服.装载批列表() if b["走廊编号"] == 编号]
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_并发夹具装载撞上停用提交必须回滚(app_client, monkeypatch):
    client = await app_client()
    try:
        await _登录(client)
        编号 = await _建启用走廊(client, "F")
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
        try:
            assert 进门.wait(2), "装载线程未停在写连接申请处"
            assert 走廊服.改状态(编号, "停用")["状态"] == "停用"
        finally:
            放行.set()
            t.join(5)

        assert not t.is_alive()
        assert "成" not in 结果, f"夹具装载与停用并发双成功：{结果}"
        assert 编号 in 结果["错"] and "停用" in 结果["错"]
        assert 锁定服.列表(编号) == []
        assert not [b for b in 锁定服.装载批列表() if b["走廊编号"] == 编号]
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_双会话争坑_HTTP停用对撞服务层装载(app_client, monkeypatch):
    """会话 A 走装载写口（工作线程），会话 B 走 HTTP 停用接口，停用先落盘。"""
    client = await app_client()
    try:
        await _登录(client)
        编号 = await _建启用走廊(client, "H")
        进门, 放行 = _写入门(monkeypatch)
        哈希 = _新哈希()
        结果: dict = {}

        def 会话甲装载():
            try:
                锁定服.手工装载({
                    "走廊编号": 编号,
                    "源交易哈希": 哈希,
                    "金额": 6.75,
                    "锁定高度": 400202,
                })
                结果["成"] = True
            except Exception as exc:  # noqa: BLE001
                结果["错"] = str(exc)

        t = threading.Thread(target=会话甲装载)
        t.start()
        try:
            assert 进门.wait(2)
            r = await client.post("/api/corridors/status", json={"编号": 编号, "状态": "停用"})
            assert r.status == 200, await r.text()
        finally:
            放行.set()
            t.join(5)

        assert "成" not in 结果, f"双会话争坑双成功：{结果}"
        # 对撞之后再从 HTTP 写口装载，仍须联拒并带拒因
        r = await client.post("/api/locks/manual", json={
            "走廊编号": 编号,
            "源交易哈希": _新哈希(),
            "金额": 1.0,
            "锁定高度": 400203,
        })
        assert r.status == 400, await r.text()
        错 = (await r.json())["错误"]
        assert 编号 in 错 and "停用" in 错
        锁 = await (await client.get("/api/locks?走廊编号=" + 编号)).json()
        assert 锁["列表"] == []
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_不同走廊并发装载批次不互相覆盖(app_client):
    client = await app_client()
    try:
        await _登录(client)
        甲 = await _建启用走廊(client, "X")
        乙 = await _建启用走廊(client, "Y")
        屏障 = threading.Barrier(2)
        结果: list = []

        def 装(编号, 高度):
            try:
                屏障.wait(2)
                结果.append(锁定服.手工装载({
                    "走廊编号": 编号,
                    "源交易哈希": _新哈希(),
                    "金额": 9.0,
                    "锁定高度": 高度,
                }))
            except Exception as exc:  # noqa: BLE001
                结果.append(exc)

        t1 = threading.Thread(target=装, args=(甲, 400301))
        t2 = threading.Thread(target=装, args=(乙, 400302))
        t1.start(); t2.start()
        t1.join(5); t2.join(5)

        assert len(结果) == 2 and all(isinstance(x, dict) for x in 结果), 结果
        assert {x["走廊编号"] for x in 结果} == {甲, 乙}
        批 = {x["批次号"] for x in 结果}
        assert len(批) == 2, "两条走廊的装载批次被糊成同一批"
        assert len(锁定服.列表(甲)) == 1 and len(锁定服.列表(乙)) == 1
        库批 = {b["编号"] for b in 锁定服.装载批列表()}
        assert 批 <= 库批
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_停用已提交后到达的装载一律联拒多轮(app_client):
    client = await app_client()
    try:
        await _登录(client)
        编号 = await _建启用走廊(client, "R")
        await client.post("/api/corridors/status", json={"编号": 编号, "状态": "停用"})
        for i in range(5):
            try:
                锁定服.手工装载({
                    "走廊编号": 编号,
                    "源交易哈希": _新哈希(),
                    "金额": 2.0,
                    "锁定高度": 400400 + i,
                })
                raise AssertionError("第 %d 轮停用走廊仍装载成功" % i)
            except ValueError as exc:
                assert 编号 in str(exc) and "停用" in str(exc)
        assert 锁定服.列表(编号) == []
    finally:
        await client.close()
