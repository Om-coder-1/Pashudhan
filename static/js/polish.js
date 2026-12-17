"use strict";
(() => {
  const header = document.querySelector('.workspace-header, .site-header');
  if (!header) return;
  const measure = () => document.documentElement.style.setProperty('--header-height', `${Math.ceil(header.getBoundingClientRect().height)}px`);
  const menu = document.querySelector('[data-workspace-menu]');
  if (menu) {
    const small = matchMedia('(max-width:900px)');
    const sync = () => { menu.open = !small.matches; measure(); };
    sync(); small.addEventListener('change', sync);
  }
  measure();
  if ('ResizeObserver' in window) new ResizeObserver(measure).observe(header);
  window.addEventListener('resize', measure, {passive:true});
})();
