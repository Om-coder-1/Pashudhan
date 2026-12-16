"use strict";

const translate = (value) => typeof gettext === "function" ? gettext(value) : value;

for (const form of document.querySelectorAll("[data-suggestions]")) {
  const input = form.querySelector("input[type=search]");
  const results = form.querySelector("[data-suggestions-results]");
  let timer;
  let controller;
  const clear = () => {
    results.replaceChildren();
    results.hidden = true;
  };
  input.addEventListener("input", () => {
    clearTimeout(timer);
    controller?.abort();
    const term = input.value.trim();
    clear();
    if (term.length < 2) return;
    timer = setTimeout(async () => {
      controller = new AbortController();
      try {
        const url = new URL(form.dataset.suggestions, location.origin);
        url.searchParams.set("q", term);
        const response = await fetch(url, {signal: controller.signal, headers: {"Accept": "application/json"}});
        if (!response.ok) return;
        const data = await response.json();
        if (input.value.trim() !== term) return;
        for (const row of data.results) {
          const link = document.createElement("a");
          link.href = row.url;
          link.textContent = row.title;
          results.appendChild(link);
        }
        results.hidden = results.childElementCount === 0;
      } catch (error) {
        if (error.name !== "AbortError") clear();
      }
    }, 210);
  });
  form.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      clearTimeout(timer);
      controller?.abort();
      clear();
      input.focus();
    }
  });
  document.addEventListener("click", (event) => {
    if (!form.contains(event.target)) clear();
  });
}

for (const input of document.querySelectorAll('input[type=file][name=photos]')) {
  const preview = document.querySelector("[data-photo-preview]");
  if (!preview) continue;
  const urls = [];
  const maximum = Number(input.dataset.maxPhotos);
  let selected = [];
  function renderPhotos() {
    while (urls.length) URL.revokeObjectURL(urls.pop());
    preview.replaceChildren();
    selected.slice(0, maximum).forEach((file,index) => {
      if (!["image/jpeg","image/png","image/webp"].includes(file.type)) return;
      const image = new Image();
      const local = URL.createObjectURL(file);
      urls.push(local);
      image.src = local;
      image.alt = translate("Selected photo") + " · " + file.name;
      if (typeof DataTransfer === "undefined") { preview.append(image); return; }
      const item = document.createElement("div");
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "photo-remove";
      remove.textContent = translate("Remove photo");
      remove.addEventListener("click",() => {
        selected.splice(index,1);
        updateInput();
        renderPhotos();
      });
      item.append(image,remove);
      preview.append(item);
    });
  }
  function updateInput() {
    const transfer = new DataTransfer();
    for (const file of selected) transfer.items.add(file);
    input.files = transfer.files;
  }
  input.addEventListener("change", () => {
    const files = Array.from(input.files);
    if (typeof DataTransfer !== "undefined") {
      const existing = new Set(selected.map(file => JSON.stringify([file.name,file.size,file.lastModified])));
      selected.push(...files.filter(file => !existing.has(JSON.stringify([file.name,file.size,file.lastModified]))));
      updateInput();
    } else {
      selected = files;
    }
    renderPhotos();
  });
}
function setupPrintButtons(root) {
  for (const button of root.querySelectorAll("[data-print]")) {
    button.hidden = false;
    button.addEventListener("click", () => window.print());
  }
}
setupPrintButtons(document);
document.addEventListener("market:updated", event => setupPrintButtons(event.detail));


const checkout = document.querySelector("[data-checkout]");
if (checkout) {
  const fulfilment = checkout.elements.namedItem("fulfilment");
  const savedAddress = checkout.elements.namedItem("saved_address");
  function updateDelivery() {
    checkout.querySelector("[data-delivery-fields]").hidden = fulfilment.value !== "DELIVERY";
    checkout.querySelector("[data-new-address]").hidden = Boolean(savedAddress.value);
  }
  fulfilment.addEventListener("change", updateDelivery);
  savedAddress.addEventListener("change", updateDelivery);
  updateDelivery();
}

const catalogState = document.querySelector(".filters select[name=state]");
if (catalogState) {
  catalogState.addEventListener("change", () => {
    catalogState.form.elements.namedItem("district").value = "";
  });
}

const workspaceMenu = document.querySelector("[data-workspace-menu]");
if (workspaceMenu) {
  const smallWorkspace = matchMedia("(max-width: 900px)");
  const syncWorkspace = () => { workspaceMenu.open = !smallWorkspace.matches; };
  syncWorkspace();
  smallWorkspace.addEventListener("change", syncWorkspace);
}

for (const gallery of document.querySelectorAll("[data-review-gallery]")) {
  const primary = gallery.querySelector(".review-main-photo");
  gallery.addEventListener("click", event => {
    const photo = event.target.closest("[data-review-photo]");
    if (!photo || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    gallery.querySelector('[aria-current="true"]')?.removeAttribute("aria-current");
    photo.setAttribute("aria-current", "true");
    primary.href = photo.href;
    primary.querySelector("img").src = photo.href;
  });
}
