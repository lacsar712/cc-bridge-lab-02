"""跨链走廊名册。"""
from __future__ import annotations

from app.db import 连接

停用装载拒因 = "走廊已停用，装载写口联拒（只可查阅，不可再装锁定）"


def _带拒因(row: dict) -> dict:
    row = dict(row)
    row["装载拒因"] = 停用装载拒因 if row["状态"] == "停用" else ""
    return row


def 列表(含停用: bool = True) -> list[dict]:
    conn = 连接()
    try:
        sql = "SELECT * FROM 走廊"
        if not 含停用:
            sql += " WHERE 状态='启用'"
        sql += " ORDER BY 编号"
        rows = conn.execute(sql).fetchall()
        return [_带拒因(r) for r in rows]
    finally:
        conn.close()


def 取(编号: str) -> dict:
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 走廊 WHERE 编号=?", (编号,)).fetchone()
        if not row:
            raise ValueError(f"走廊不存在：{编号}")
        return _带拒因(row)
    finally:
        conn.close()


def 新增(payload: dict) -> dict:
    编号 = str(payload.get("编号", "")).strip()
    名称 = str(payload.get("名称", "")).strip()
    源链 = str(payload.get("源链", "")).strip()
    目标链 = str(payload.get("目标链", "")).strip()
    资产 = str(payload.get("资产符号", "")).strip()
    超时 = int(payload.get("超时小时", 24))
    状态 = str(payload.get("状态", "启用")).strip() or "启用"
    备注 = str(payload.get("备注", "")).strip()
    if not 编号 or not 名称 or not 源链 or not 目标链 or not 资产:
        raise ValueError("走廊编号、名称、源链、目标链、资产符号都要填")
    if 源链 == 目标链:
        raise ValueError("源链与目标链不能相同")
    if 超时 < 1:
        raise ValueError("超时小时至少为 1")
    if 状态 not in ("启用", "停用"):
        raise ValueError("状态只能是启用或停用")
    conn = 连接()
    try:
        if conn.execute("SELECT 1 FROM 走廊 WHERE 编号=?", (编号,)).fetchone():
            raise ValueError("走廊编号已存在")
        conn.execute(
            "INSERT INTO 走廊(编号, 名称, 源链, 目标链, 资产符号, 超时小时, 状态, 备注) VALUES (?,?,?,?,?,?,?,?)",
            (编号, 名称, 源链, 目标链, 资产, 超时, 状态, 备注),
        )
        conn.commit()
    finally:
        conn.close()
    return 取(编号)


def 改状态(编号: str, 状态: str) -> dict:
    if 状态 not in ("启用", "停用"):
        raise ValueError("状态只能是启用或停用")
    取(编号)
    conn = 连接()
    try:
        conn.execute("UPDATE 走廊 SET 状态=? WHERE 编号=?", (状态, 编号))
        conn.commit()
    finally:
        conn.close()
    return 取(编号)


def 改超时(编号: str, 超时小时: int) -> dict:
    if 超时小时 < 1:
        raise ValueError("超时小时至少为 1")
    取(编号)
    conn = 连接()
    try:
        conn.execute("UPDATE 走廊 SET 超时小时=? WHERE 编号=?", (超时小时, 编号))
        conn.commit()
    finally:
        conn.close()
    return 取(编号)
