"use strict";

(() => {
  const interval = 8000;
  const badge = document.querySelector("[data-live-notices]");
  const panels = Array.from(document.querySelectorAll("[data-live-panel]"));
  if (!badge && !panels.length) return;

  const owner = document.body.dataset.liveUser;
  const mode = document.body.dataset.liveMode;
  const dirtyForms = new WeakSet();
  const snapshots = new Map();
  let pending;
  let timer;

  function signature(panel) {
    const copy = panel.cloneNode(true);
    for (const field of copy.querySelectorAll('input[name="csrfmiddlewaretoken"]')) {
      field.removeAttribute("value");
    }
    return copy.innerHTML;
  }

  for (const panel of panels) snapshots.set(panel.dataset.livePanel, signature(panel));

  function trackEdit(event) {
    const form = event.target.form;
    if (form?.closest("[data-live-panel]")) dirtyForms.add(form);
  }
  document.addEventListener("input", trackEdit);
  document.addEventListener("change", trackEdit);
  document.addEventListener("reset", event => dirtyForms.delete(event.target));

  function renderPanels(doc) {
    const fresh = new Map(Array.from(doc.querySelectorAll("[data-live-panel]"), panel =>
      [panel.dataset.livePanel, panel]));
    for (const panel of panels) {
      const key = panel.dataset.livePanel;
      const next = fresh.get(key);
      if (!next) continue;
      const state = signature(next);
      if (snapshots.get(key) === state || panel.contains(document.activeElement) ||
          panel.querySelector("details.map-widget[open]") ||
          Array.from(panel.querySelectorAll("form")).some(form => dirtyForms.has(form))) continue;
      panel.replaceChildren(...next.childNodes);
      snapshots.set(key, state);
      document.dispatchEvent(new CustomEvent("market:updated", {detail: panel}));
    }
  }

  function setUnread(count) {
    if (!badge || !Number.isInteger(count)) return;
    const value = badge.querySelector("span");
    value.hidden = count === 0;
    value.textContent = count || "";
  }

  function schedule() {
    clearTimeout(timer);
    if (!document.hidden) timer = setTimeout(refresh, interval);
  }

  async function refresh() {
    if (document.hidden || pending) return;
    const controller = new AbortController();
    pending = controller;
    const timeout = setTimeout(() => controller.abort(), interval);
    try {
      const response = await fetch(panels.length ? location.href : badge.dataset.liveNotices, {
        signal: controller.signal, cache: "no-store", redirect: "error",
        headers: {"X-Pashudhan-Live": "1"},
      });
      if (!response.ok || document.hidden) return;
      if (panels.length) {
        const doc = new DOMParser().parseFromString(await response.text(), "text/html");
        if (doc.body.dataset.liveUser !== owner || doc.body.dataset.liveMode !== mode) return;
        renderPanels(doc);
        if (badge) setUnread(Number(doc.querySelector("[data-live-notices] span")?.textContent || 0));
      } else {
        const data = await response.json();
        if (String(data.user) === owner) setUnread(data.unread);
      }
    } catch {
      // Keep the current view during a disconnect and try again on the next interval.
    } finally {
      clearTimeout(timeout);
      pending = null;
      schedule();
    }
  }

  document.addEventListener("visibilitychange", () => {
    clearTimeout(timer);
    if (document.hidden) pending?.abort();
    else refresh();
  });
  schedule();
})();
