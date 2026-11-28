"""总览统计。"""
from __future__ import annotations

from app.db import 连接
from app.services.走廊 import 停用装载拒因


def 概览() -> dict:
    conn = 连接()
    try:
        def c(sql: str) -> int:
            return int(conn.execute(sql).fetchone()[0])

        启用锁定 = c(
            "SELECT COUNT(*) FROM 锁定收据 l JOIN 走廊 c ON c.编号=l.走廊编号 WHERE c.状态='启用'"
        )
        停用锁定 = c(
            "SELECT COUNT(*) FROM 锁定收据 l JOIN 走廊 c ON c.编号=l.走廊编号 WHERE c.状态='停用'"
        )
        return {
            "走廊启用": c("SELECT COUNT(*) FROM 走廊 WHERE 状态='启用'"),
            "走廊停用": c("SELECT COUNT(*) FROM 走廊 WHERE 状态='停用'"),
            # 簿面改看启用走廊集合：启用/停用锁定口径当场拆开，停用影子不计入启用齐套
            "启用走廊锁定数": 启用锁定,
            "停用走廊锁定数": 停用锁定,
            "锁定总数": 启用锁定 + 停用锁定,
            "锁定待证": c("SELECT COUNT(*) FROM 锁定收据 WHERE 状态='待证'"),
            "锁定已证": c("SELECT COUNT(*) FROM 锁定收据 WHERE 状态='已证'"),
            "锁定已铸": c("SELECT COUNT(*) FROM 锁定收据 WHERE 状态='已铸'"),
            "锁定回退": c("SELECT COUNT(*) FROM 锁定收据 WHERE 状态='超时回退'"),
            "证明通过": c("SELECT COUNT(*) FROM 证明单 WHERE 状态='通过'"),
            "铸入条数": c("SELECT COUNT(*) FROM 铸入账 WHERE 状态='已铸入'"),
            "回退待办": c("SELECT COUNT(*) FROM 回退匣 WHERE 状态='待回退'"),
            "贯验落差": c("SELECT COUNT(*) FROM 贯验报告 WHERE 结论='落差'"),
        }
    finally:
        conn.close()


def 走廊水位() -> list[dict]:
    conn = 连接()
    try:
        rows = conn.execute(
            """
            SELECT c.编号, c.名称, c.状态,
              (SELECT COUNT(*) FROM 锁定收据 l WHERE l.走廊编号=c.编号) AS 锁定数,
              (SELECT COALESCE(SUM(金额),0) FROM 锁定收据 l WHERE l.走廊编号=c.编号) AS 锁定金额,
              (SELECT COUNT(*) FROM 铸入账 m JOIN 锁定收据 l ON l.编号=m.锁定编号 WHERE l.走廊编号=c.编号 AND m.状态='已铸入') AS 铸入数
            FROM 走廊 c
            ORDER BY c.编号
            """
        ).fetchall()
        out = []
        for r in rows:
            row = dict(r)
            锁定数 = int(row["锁定数"])
            # 同一条走廊的状态只有一个值：启用/停用指纹段按当前状态位当场拆开，不混读
            row["启用锁定数"] = 锁定数 if row["状态"] == "启用" else 0
            row["停用锁定数"] = 锁定数 if row["状态"] == "停用" else 0
            # 正式轨与停用指纹段同行可读，停用行写得出拒因
            row["装载拒因"] = 停用装载拒因 if row["状态"] == "停用" else ""
            out.append(row)
        return out
    finally:
        conn.close()
