import { api, badge, esc, mountShell } from "../api.js";

async function main() {
  await mountShell("总览");
  const box = document.getElementById("main");
  const data = await api("/api/overview");
  const g = data.概览;
  const cards = Object.entries(g).map(([k, v]) => `<div class="card"><div class="k">${esc(k)}</div><div class="v">${esc(v)}</div></div>`).join("");
  const rows = (data.走廊水位 || []).map((r) => `
    <tr>
      <td>${esc(r.编号)}</td>
      <td>${esc(r.名称)}</td>
      <td>${badge(r.状态, window.__状态色)}</td>
      <td>${esc(r.锁定数)}</td>
      <td>${esc(r.启用锁定数)}</td>
      <td>${esc(r.停用锁定数)}</td>
      <td>${esc(r.锁定金额)}</td>
      <td>${esc(r.铸入数)}</td>
      <td class="拒因">${r.状态 === "停用" ? esc(r.装载拒因 || "走廊已停用，装载写口联拒") : ""}</td>
    </tr>`).join("");
  box.innerHTML = `
    <div class="panel"><h2>水位卡片</h2><div class="grid">${cards}</div></div>
    <div class="panel"><h2>走廊水位</h2>
      <table><thead><tr><th>编号</th><th>名称</th><th>状态</th><th>锁定数</th><th>启用锁定</th><th>停用锁定</th><th>锁定金额</th><th>铸入数</th><th>装载拒因</th></tr></thead>
      <tbody>${rows || "<tr><td colspan=9>暂无</td></tr>"}</tbody></table>
    </div>`;
}
main().catch((e) => { document.getElementById("main").textContent = e.message; });
