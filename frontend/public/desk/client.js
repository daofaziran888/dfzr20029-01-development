export const $ = (id) => document.getElementById(id);
export function notify(message, error = false) {
  $("status").textContent = message;
  $("status").classList.toggle("error", error);
}
export function site() {
  // 旧书签仍是旧入口；根地址是新入口。两边都是可离线续办的“站”。
  return location.pathname.startsWith("/desk/") ? "legacy-desk" : "root-desk";
}
export function remember(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* 存储不可用时仍按一次继续，不阻断提交 */
  }
}
export function recall(key) {
  try {
    return JSON.parse(localStorage.getItem(key) || "null");
  } catch {
    return null;
  }
}
export function forget(key) {
  try {
    localStorage.removeItem(key);
  } catch {
    /* 存储不可用时无需清理 */
  }
}
export async function api(path, data) {
  const response = await fetch(
    path,
    data === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        },
  );
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(
      typeof body.detail === "string"
        ? body.detail
        : `请求失败（${response.status}）`,
    );
  }
  return response.json();
}
/** 唯一续办名额由服务端仲裁，同一凭据两站同时申领也只批一份。 */
export async function claim(ticket, { progress = 0, compatibility = 0, release = false, recover = false } = {}) {
  try {
    const state = recall(`desk:slot:${ticket}`);
    if (state && state.site === site() && state.granted) {
      const again = await api("/api/sentiment/review/slots", {
        ticket, site: site(), progress, compatibility, recover,
      });
      remember(`desk:slot:${ticket}`, again);
      return again;
    }
    const result = await api("/api/sentiment/review/slots", {
      ticket, site: site(), progress, compatibility, release, recover,
    });
    remember(`desk:slot:${ticket}`, result);
    return result;
  } catch (err) {
    // 断网时保留已签材料完整内容，恢复后据此回查并接手剩余工作。
    remember(`desk:slot:${ticket}`, {
      ticket, site: site(), granted: false, offline: true,
      held: recall(`desk:feedback:${ticket.split(":")[1]}`),
    });
    remember("desk:offline", { ticket, at: Date.now(), release });
    throw err;
  }
}
export function action(element, event, fn) {
  let busy = false;
  element.addEventListener(event, async (e) => {
    e.preventDefault();
    if (busy) return;
    busy = true;
    element.setAttribute("aria-busy", "true");
    try {
      await fn();
    } catch (err) {
      notify(err.message, true);
    } finally {
      busy = false;
      element.removeAttribute("aria-busy");
    }
  });
}
export function list(items, render, empty) {
  const nodes = items.map((item) => {
    const article = document.createElement("article");
    render(article, item);
    return article;
  });
  $("items").replaceChildren(...(nodes.length ? nodes : [empty]));
}
