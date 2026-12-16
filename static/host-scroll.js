// Restore the host's position after a reveal/hide POST redirects back here.
(() => {
  const key = 'bar-feud:reveal-scroll:' + location.pathname;
  try {
    const saved = sessionStorage.getItem(key);
    if (saved !== null) {
      sessionStorage.removeItem(key);
      const y = Number(saved);
      if (Number.isFinite(y) && y >= 0) {
        const restore = () => window.scrollTo(0, y);
        if (document.readyState === 'complete') restore();
        else window.addEventListener('load', restore, {once: true});
      }
    }
  } catch (_) { /* Storage may be disabled. */ }
  document.addEventListener('submit', event => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    const path = new URL(form.action, location.href).pathname;
    if (!/^\/round\/\d+\/(?:reveal\/\d+|reveal-all|hide-all|submit-answer|add-answer|max-answers|remove-response)$/.test(path)) return;
    try { sessionStorage.setItem(key, String(window.scrollY)); } catch (_) {}
  });
})();
