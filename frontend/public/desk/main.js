import { $, api, list, action, notify, site, claim, remember, recall, forget } from "./client.js";

// 本次页面受理的原文字，深链/返回时据此恢复而不是重交。
const ADDRESS = /(?:[?&]id=(\d+))/;
const PENDING = "desk:prediction";
const OFFLINE = "desk:offline";

let current;

function render(item) {
  current = item;
  $("result").hidden = false;
  $("prediction").textContent = `#${item.id} · ${
    item.reviewed || item.suggested || "证据不足，待人工复核"
  } · 样本相似度 ${Math.round(item.score * 100)}%`;
  $("example").textContent = item.example
    ? `相近样本：${item.example}`
    : "没有相同的文本特征";
  $("label").value = item.reviewed || item.suggested || "";
}

function compatibilityOf() {
  // 根地址的轻量入口与旧工作台脚本更贴近，迁移兼容度记 2；旧书签记 1。
  return site() === "root-desk" ? 2 : 1;
}

function ticketFor(item) {
  // 迁移凭据绑定受理编号；旧书签与新入口拿到的是同一份凭据。
  return `feedback:${item.id}:${item.client || "anon"}`;
}

async function refresh() {
  const data = await api("/api/triage/recent");
  if (!$("label").options.length)
    $("label").replaceChildren(
      new Option("请选择主题", ""),
      ...data.labels.map((t) => new Option(t, t)),
    );
  list(
    data.items,
    (el, row) => {
      const text = document.createElement("p");
      text.textContent = row.text;
      const open = document.createElement("button");
      open.className = "secondary";
      open.dataset.id = String(row.id);
      open.textContent = row.reviewed
        ? `查看复核 · ${row.reviewed}`
        : `复核 · ${row.suggested || "待判断"}`;
      open.onclick = () => render(row);
      el.append(text, open);
    },
    "尚无反馈。",
  );
}

action($("form"), "submit", async () => {
  const text = $("message").value;
  // 一次继续：同一条原文沿用同一个 client 令牌，断网重试不会落第二份记录。
  const pending = recall(PENDING);
  const client =
    pending && pending.text === text ? pending.client : crypto.randomUUID();
  remember(PENDING, { text, client });
  const item = await api("/api/triage/predict", { text, client, site: site() });
  remember("desk:handled", { id: item.id, client, text });
  remember(`desk:feedback:${item.id}`, item);
  render(item);
  await refresh();
  notify(item.decision?.reused ? "已回到原受理回执" : "预测已保存");
});

action($("review"), "submit", async () => {
  if (!$("label").value) throw new Error("请选择确认的主题");
  if (!current) throw new Error("请先选择一条反馈");
  const ticket = ticketFor(current);
  // 同一凭据只有一个续办名额；未拿到名额的一站只回查，等恢复后接手。
  const slot = await claim(ticket, { progress: 1, compatibility: compatibilityOf() });
  if (!slot.granted) {
    notify(`续办名额在 ${slot.holder}，本页保留回查`);
    return;
  }
  const item = await api(`/api/triage/${current.id}/review`, {
    label: $("label").value,
    site: site(),
    client: current.client,
    ticket,
  });
  remember(`desk:feedback:${item.id}`, item);
  current = item;
  await refresh();
  notify(
    item.decision?.reused
      ? `已由 ${item.reviewer || "另一站"} 签回，本页保留回查`
      : "复核已保存，后续判断将使用该样本",
  );
});

async function boot() {
  // 导航恢复/刷新时只回显最近一次已受理的回执，绝不重交上一条预测。
  const handled = recall("desk:handled");
  const id = Number((location.search.match(ADDRESS) || [])[1]) || handled?.id;
  const cached = id ? recall(`desk:feedback:${id}`) : null;
  if (cached) render(cached);
  // 先取近期反馈（首屏关键请求），深链回查随后补上并刷新清单。
  await refresh();
  if (id && !cached) {
    try {
      const item = await api(`/api/triage/${id}`);
      remember(`desk:feedback:${id}`, item);
      render(item);
    } catch (e) {
      notify(e.message, true);
    }
  }
  const offline = recall(OFFLINE);
  if (offline && offline.ticket) {
    // 恢复后自动接手剩余工作：先回查，再按兼容程度/进度申领名额。
    try {
      const slot = await claim(offline.ticket, {
        recover: true, progress: 1, compatibility: compatibilityOf(),
      });
      if (slot.granted) {
        // 拿到名额并接手后才清掉离线标记，避免下次打开重复申领。
        forget(OFFLINE);
        notify("已恢复，接手剩余复核");
      } else {
        // 另一站仍在线持有名额：保留标记，等对方释放后再自动接手。
        notify(`续办名额在 ${slot.holder}，本页保留回查`, true);
      }
    } catch {
      /* 仍未联网，保持离线保护 */
    }
  }
}

boot().catch((e) => notify(e.message, true));
