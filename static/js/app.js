/* Travel Setu front-end behaviour. Every feature here enhances a page that already works without JavaScript. */
(function () {
  'use strict';
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || '';
  const iconHref = (name) => `${document.querySelector('link[rel="stylesheet"][href*="app.css"]').href.replace(/css\/app\.css.*/, '')}icons.svg#i-${name}`;

  function toast(message, tone = 'success') {
    const host = document.getElementById('toasts');
    if (!host) return;
    const el = document.createElement('div');
    el.className = `toast toast-${tone}`;
    el.innerHTML = `<svg class="icon" aria-hidden="true"><use href="${iconHref(tone === 'success' ? 'circle-check' : 'triangle-alert')}"></use></svg><span></span><button type="button" aria-label="Dismiss" data-dismiss><svg class="icon icon-sm" aria-hidden="true"><use href="${iconHref('x')}"></use></svg></button>`;
    el.querySelector('span').textContent = message;
    host.appendChild(el);
    if (tone === 'success') setTimeout(() => el.remove(), 6000);
  }
  window.tsToast = toast;

  async function postJSON(url, body) {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf, Accept: 'application/json' },
      body: JSON.stringify(body || {}),
      credentials: 'same-origin',
    });
    let data = {};
    try { data = await res.json(); } catch (_) { /* non-JSON error page */ }
    if (!res.ok) throw new Error(data.error || 'Could not save. Check your connection and try again.');
    return data;
  }
  window.tsPost = postJSON;

  // Navigation toggle (mobile)
  document.querySelector('[data-nav-toggle]')?.addEventListener('click', (e) => {
    const header = document.getElementById('siteHeader');
    const open = header.classList.toggle('nav-open');
    e.currentTarget.setAttribute('aria-expanded', String(open));
  });

  // Close the account menu on outside click / Escape
  document.addEventListener('click', (e) => {
    document.querySelectorAll('details.account-menu[open]').forEach((d) => { if (!d.contains(e.target)) d.removeAttribute('open'); });
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') document.querySelectorAll('details.account-menu[open]').forEach((d) => d.removeAttribute('open'));
  });

  // Toasts: dismiss, and auto-hide success messages
  document.addEventListener('click', (e) => { const b = e.target.closest('[data-dismiss]'); if (b) b.closest('.toast')?.remove(); });
  document.querySelectorAll('.toast-success, .toast-info').forEach((t) => setTimeout(() => t.remove(), 7000));

  // Confirmation dialogs for destructive forms
  const dialog = document.getElementById('confirmDialog');
  document.addEventListener('submit', (e) => {
    const form = e.target;
    if (!form.matches('form[data-confirm-title]') || form.dataset.confirmed === '1' || !dialog?.showModal) return;
    e.preventDefault();
    dialog.querySelector('#confirmTitle').textContent = form.dataset.confirmTitle;
    dialog.querySelector('#confirmMessage').textContent = form.dataset.confirmMessage || '';
    dialog.querySelector('#confirmOk').textContent = form.dataset.confirmLabel || 'Confirm';
    dialog.returnValue = '';
    dialog.showModal();
    dialog.addEventListener('close', function onClose() {
      dialog.removeEventListener('close', onClose);
      if (dialog.returnValue === 'confirm') { form.dataset.confirmed = '1'; form.requestSubmit ? form.requestSubmit() : form.submit(); }
    });
  });

  // Prevent double submission
  document.addEventListener('submit', (e) => {
    if (e.defaultPrevented) return;
    const btn = e.target.querySelector('button[type="submit"]:not([data-allow-repeat])');
    if (btn) setTimeout(() => { btn.disabled = true; btn.setAttribute('aria-busy', 'true'); }, 0);
  });

  // Multi-step forms: [data-steps] with fieldsets [data-step]; data entered is kept while moving between steps.
  document.querySelectorAll('form[data-steps]').forEach((form) => {
    const steps = [...form.querySelectorAll('[data-step]')];
    const markers = [...document.querySelectorAll('[data-step-marker]')];
    let current = Math.max(0, steps.findIndex((s) => s.querySelector('[aria-invalid="true"]')));
    function show(i) {
      current = i;
      steps.forEach((s, j) => { s.hidden = j !== i; });
      markers.forEach((m, j) => { m.toggleAttribute('aria-current', j === i); if (j === i) m.setAttribute('aria-current', 'step'); m.classList.toggle('done', j < i); });
      steps[i].querySelector('input, select, textarea')?.focus({ preventScroll: true });
    }
    form.addEventListener('click', (e) => {
      if (e.target.closest('[data-next]')) {
        const fields = [...steps[current].querySelectorAll('input, select, textarea')];
        const bad = fields.find((f) => !f.checkValidity());
        if (bad) { bad.reportValidity(); return; }
        show(Math.min(current + 1, steps.length - 1));
      }
      if (e.target.closest('[data-prev]')) show(Math.max(current - 1, 0));
    });
    show(current);
  });

  // Keep the end date on or after the start date
  document.querySelectorAll('[data-date-start]').forEach((start) => {
    const end = document.getElementById(start.dataset.dateStart);
    const sync = () => { if (end) { end.min = start.value; if (end.value && end.value < start.value) end.value = start.value; } };
    start.addEventListener('change', sync); sync();
  });

  // File inputs: check type and size before uploading
  document.querySelectorAll('input[type="file"][data-max-bytes]').forEach((input) => {
    input.addEventListener('change', () => {
      const max = Number(input.dataset.maxBytes);
      const tooBig = [...input.files].find((f) => f.size > max);
      input.setCustomValidity(tooBig ? `${tooBig.name} is larger than ${Math.round(max / 1048576)} MB.` : '');
      input.reportValidity();
    });
  });

  // Copy-to-clipboard buttons
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-copy]');
    if (!b) return;
    try { await navigator.clipboard.writeText(b.dataset.copy); toast('Link copied.'); } catch (_) { toast('Copy failed. Select the link and copy it manually.', 'warning'); }
  });

  // List / map view switch (small screens)
  document.querySelectorAll('[data-view-target]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const split = document.getElementById(btn.dataset.viewTarget);
      split.dataset.view = btn.dataset.view;
      document.querySelectorAll(`[data-view-target="${btn.dataset.viewTarget}"]`).forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
      if (btn.dataset.view === 'map') window.dispatchEvent(new Event('ts:map-visible'));
    });
  });

  // ── Itinerary planner: drag and drop + accessible move buttons, both persisted on the server ──
  const planner = document.querySelector('[data-planner]');
  if (planner) {
    const reorderUrl = (id) => planner.dataset.reorderUrl.replace('/0/', `/${id}/`);
    let dragged = null;
    let origin = null;

    function itemsOf(list) { return [...list.querySelectorAll(':scope > .item')]; }
    function refreshEmpty() {
      planner.querySelectorAll('.day-items').forEach((list) => {
        const empty = list.querySelector('.day-empty');
        if (empty) empty.hidden = itemsOf(list).length > 0;
      });
    }
    async function persist(item, list, rollback) {
      const position = itemsOf(list).indexOf(item);
      item.classList.add('is-saving');
      try {
        await postJSON(reorderUrl(item.dataset.itemId), { day_index: Number(list.dataset.day), position });
        item.dataset.day = list.dataset.day;
        planner.dispatchEvent(new CustomEvent('ts:planner-changed'));
      } catch (err) {
        rollback();
        toast(err.message, 'danger');
      } finally {
        item.classList.remove('is-saving');
        refreshEmpty();
      }
    }

    planner.addEventListener('dragstart', (e) => {
      const item = e.target.closest('.item[draggable="true"]');
      if (!item) return;
      dragged = item;
      origin = { list: item.parentElement, next: item.nextElementSibling };
      item.classList.add('dragging');
      e.dataTransfer.effectAllowed = 'move';
      e.dataTransfer.setData('text/plain', item.dataset.itemId);
    });
    planner.addEventListener('dragend', () => {
      dragged?.classList.remove('dragging');
      planner.querySelectorAll('.drag-over').forEach((l) => l.classList.remove('drag-over'));
    });
    planner.addEventListener('dragover', (e) => {
      const list = e.target.closest('.day-items');
      if (!list || !dragged) return;
      e.preventDefault();
      planner.querySelectorAll('.drag-over').forEach((l) => l !== list && l.classList.remove('drag-over'));
      list.classList.add('drag-over');
      const after = itemsOf(list).filter((i) => i !== dragged).find((i) => {
        const r = i.getBoundingClientRect();
        return e.clientY < r.top + r.height / 2;
      });
      if (after) list.insertBefore(dragged, after); else list.insertBefore(dragged, list.querySelector('.day-empty'));
    });
    planner.addEventListener('drop', (e) => {
      const list = e.target.closest('.day-items');
      if (!list || !dragged) return;
      e.preventDefault();
      list.classList.remove('drag-over');
      const item = dragged; const o = origin;
      persist(item, list, () => o.list.insertBefore(item, o.next));
    });

    // Move buttons: up / down within a day, or to the previous / next day.
    planner.addEventListener('submit', (e) => {
      const form = e.target.closest('form[data-move]');
      if (!form) return;
      e.preventDefault();
      const item = form.closest('.item');
      const list = item.parentElement;
      const o = { list, next: item.nextElementSibling };
      const dir = form.dataset.move;
      const siblings = itemsOf(list);
      const idx = siblings.indexOf(item);
      if (dir === 'up' && idx > 0) list.insertBefore(item, siblings[idx - 1]);
      else if (dir === 'down' && idx < siblings.length - 1) list.insertBefore(siblings[idx + 1], item);
      else if (dir === 'prev-day' || dir === 'next-day') {
        const lists = [...planner.querySelectorAll('.day-items')];
        const target = lists[lists.indexOf(list) + (dir === 'prev-day' ? -1 : 1)];
        if (!target) return;
        target.insertBefore(item, target.querySelector('.day-empty'));
        persist(item, target, () => o.list.insertBefore(item, o.next));
        item.querySelector('.drag-handle')?.focus();
        return;
      } else return;
      persist(item, list, () => o.list.insertBefore(item, o.next));
      form.querySelector('button')?.focus();
    });
    refreshEmpty();
  }
})();
