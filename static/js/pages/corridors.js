import { api, badge, esc, mountShell } from "../api.js";

async function refresh() {
  const data = await api("/api/corridors");
  const tb = document.getElementById("tb");
  tb.innerHTML = data.列表.map((r) => `
    <tr>
      <td>${esc(r.编号)}</td>
      <td>${esc(r.名称)}</td>
      <td>${esc(r.源链)} → ${esc(r.目标链)}</td>
      <td>${esc(r.资产符号)}</td>
      <td>${esc(r.超时小时)}h</td>
      <td>${badge(r.状态, window.__状态色)}</td>
      <td>${esc(r.备注)}</td>
      <td class="拒因">${r.状态 === "停用" ? esc(r.装载拒因 || "走廊已停用，装载写口联拒") : ""}</td>
      <td>
        <button class="次" data-act="toggle" data-id="${esc(r.编号)}" data-st="${r.状态 === "启用" ? "停用" : "启用"}">${r.状态 === "启用" ? "停用" : "启用"}</button>
      </td>
    </tr>`).join("");
}

async function main() {
  await mountShell("走廊");
  document.getElementById("main").innerHTML = `
    <div class="panel">
      <h2>新增走廊</h2>
      <div class="row">
        <label>编号<input id="编号" placeholder="CR-xxx" /></label>
        <label>名称<input id="名称" /></label>
        <label>源链<input id="源链" /></label>
        <label>目标链<input id="目标链" /></label>
        <label>资产<input id="资产符号" value="USDC" /></label>
        <label>超时小时<input id="超时小时" type="number" value="24" /></label>
        <button id="add">保存</button>
      </div>
      <p class="提示" id="msg"></p>
    </div>
    <div class="panel">
      <h2>走廊名册</h2>
      <table><thead><tr><th>编号</th><th>名称</th><th>链路</th><th>资产</th><th>超时</th><th>状态</th><th>备注</th><th>装载拒因</th><th>操作</th></tr></thead>
      <tbody id="tb"></tbody></table>
    </div>`;
  document.getElementById("add").onclick = async () => {
    const msg = document.getElementById("msg");
    try {
      await api("/api/corridors", { method: "POST", body: {
        编号: 编号.value, 名称: 名称.value, 源链: 源链.value, 目标链: 目标链.value,
        资产符号: 资产符号.value, 超时小时: Number(超时小时.value),
      }});
      msg.textContent = "已保存";
      await refresh();
    } catch (e) { msg.textContent = e.message; }
  };
  document.getElementById("tb").onclick = async (ev) => {
    const btn = ev.target.closest("button[data-act=toggle]");
    if (!btn) return;
    const msg = document.getElementById("msg");
    try {
      await api("/api/corridors/status", { method: "POST", body: { 编号: btn.dataset.id, 状态: btn.dataset.st } });
      msg.textContent = btn.dataset.st === "停用"
        ? `走廊 ${btn.dataset.id} 已停用，装载写口将联拒`
        : `走廊 ${btn.dataset.id} 已恢复启用，可继续装载`;
      await refresh();
    } catch (e) { msg.textContent = e.message; }
  };
  await refresh();
}
main().catch((e) => { document.getElementById("main").textContent = e.message; });
