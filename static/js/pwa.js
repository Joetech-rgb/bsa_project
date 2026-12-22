/* BSA install-on-phone helper: registers the service worker and offers an "Install app" banner. */
(function () {
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(function () {});
    });
  }
  return; // install banner turned off
  var standalone = (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) || window.navigator.standalone;
  if (standalone) return;
  var KEY = 'bsaInstallDismissed';
  try { if (Date.now() - Number(localStorage.getItem(KEY) || 0) < 7 * 86400000) return; } catch (e) {}

  var deferred = null, bar = null;

  function hide(remember) {
    if (bar && bar.parentNode) bar.parentNode.removeChild(bar);
    bar = null;
    if (remember) { try { localStorage.setItem(KEY, String(Date.now())); } catch (e) {} }
  }

  function show(canInstall) {
    if (bar) return;
    bar = document.createElement('div');
    bar.style.cssText = 'position:fixed;left:12px;right:12px;bottom:78px;z-index:2000;background:#0b1f4d;color:#fff;' +
      'border-radius:14px;padding:12px 14px;display:flex;align-items:center;gap:12px;box-shadow:0 8px 24px rgba(0,0,0,.25);' +
      'font:600 0.85rem/1.3 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;';
    var text = document.createElement('div');
    text.style.cssText = 'flex:1;min-width:0;';
    text.textContent = canInstall
      ? 'Install BSA on your phone for one-tap access from your home screen.'
      : 'To install: tap the Share button, then "Add to Home Screen".';
    bar.appendChild(text);
    if (canInstall) {
      var go = document.createElement('button');
      go.type = 'button';
      go.textContent = 'Install';
      go.style.cssText = 'background:#d99a1b;color:#0b1f4d;border:none;border-radius:10px;padding:9px 16px;font-weight:800;cursor:pointer;';
      go.addEventListener('click', function () {
        if (!deferred) return;
        deferred.prompt();
        deferred.userChoice.then(function () { deferred = null; hide(false); });
      });
      bar.appendChild(go);
    }
    var x = document.createElement('button');
    x.type = 'button';
    x.setAttribute('aria-label', 'Dismiss');
    x.textContent = '\u00d7';
    x.style.cssText = 'background:none;border:none;color:#fff;font-size:1.5rem;line-height:1;cursor:pointer;padding:0 4px;';
    x.addEventListener('click', function () { hide(true); });
    bar.appendChild(x);
    document.body.appendChild(bar);
  }

  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    deferred = e;
    show(true);
  });
  window.addEventListener('appinstalled', function () { hide(false); });

  var ua = navigator.userAgent || '';
  var ios = /iphone|ipad|ipod/i.test(ua) && !window.MSStream;
  var safari = /safari/i.test(ua) && !/crios|fxios|edgios|gsa/i.test(ua);
  if (ios && safari) { window.addEventListener('load', function () { setTimeout(function () { show(false); }, 1500); }); }
})();
