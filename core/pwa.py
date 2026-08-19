"""Make the app installable on a phone home screen.

Streamlit has no hook for editing <head>, so the manifest and icon links are
injected into the parent document from a zero-height component. Streamlit Cloud
frames the app under /~/+/, while a local run serves it at the root, so the
manifest URL is probed at runtime rather than hard-coded.
"""
import streamlit as st
import streamlit.components.v1 as components

_HEAD_JS = """
<script>
(function () {
  var doc = window.parent.document;
  if (doc.getElementById('fof-pwa-head')) return;

  var marker = doc.createElement('meta');
  marker.id = 'fof-pwa-head';
  doc.head.appendChild(marker);

  function tag(name, attrs) {
    var el = doc.createElement(name);
    Object.keys(attrs).forEach(function (k) { el.setAttribute(k, attrs[k]); });
    doc.head.appendChild(el);
    return el;
  }

  // Candidates cover both a local run and the Cloud's /~/+/ frame prefix.
  var bases = ['/app/static/', '/~/+/app/static/'];
  (function probe(i) {
    if (i >= bases.length) return;
    var base = bases[i];
    fetch(base + 'manifest.json', { method: 'GET' })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); })
      .then(function () {
        tag('link', { rel: 'manifest', href: base + 'manifest.json' });
        tag('link', { rel: 'apple-touch-icon', href: base + 'apple-touch-icon.png' });
        tag('link', { rel: 'icon', type: 'image/png', href: base + 'icon-192.png' });
      })
      .catch(function () { probe(i + 1); });
  })(0);

  tag('meta', { name: 'theme-color', content: '#1d4ed8' });
  tag('meta', { name: 'apple-mobile-web-app-capable', content: 'yes' });
  tag('meta', { name: 'mobile-web-app-capable', content: 'yes' });
  tag('meta', { name: 'apple-mobile-web-app-title', content: 'French' });
  tag('meta', {
    name: 'apple-mobile-web-app-status-bar-style', content: 'black-translucent'
  });

  // Chrome only fires this when it considers the app installable; keep it so the
  // native sheet can be opened from our own button.
  window.parent.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    window.parent.__fofInstall = e;
  });
})();
</script>
"""

_BUTTON_HTML = """
<div id="wrap" style="font-family:system-ui,-apple-system,'Segoe UI',sans-serif">
  <button id="btn" style="display:none;width:100%;padding:0.6rem 1rem;
      background:#1d4ed8;color:#fff;border:none;border-radius:10px;
      font-size:0.95rem;font-weight:600;cursor:pointer">
    Install French on the Fly
  </button>
  <div id="msg" style="font-size:0.85rem;color:#4b5563;line-height:1.45"></div>
</div>
<script>
(function () {
  var btn = document.getElementById('btn');
  var msg = document.getElementById('msg');
  var W = window.parent;
  var ua = W.navigator.userAgent;
  var isIOS = /iPad|iPhone|iPod/.test(ua) ||
              (W.navigator.platform === 'MacIntel' && W.navigator.maxTouchPoints > 1);
  var standalone = (W.matchMedia && W.matchMedia('(display-mode: standalone)').matches)
                   || W.navigator.standalone === true;

  if (standalone) {
    msg.innerHTML = '\\u2705 You are already running the installed app.';
    return;
  }
  if (isIOS) {
    msg.innerHTML = 'On iPhone/iPad, Chrome cannot install apps \\u2014 open this '
      + 'page in <b>Safari</b>, then use the steps above.';
    return;
  }

  function arm(e) {
    btn.style.display = 'block';
    msg.innerHTML = '';
    btn.onclick = function () {
      e.prompt();
      e.userChoice.then(function (c) {
        msg.innerHTML = c.outcome === 'accepted'
          ? '\\u2705 Installing \\u2014 look for the icon on your home screen.'
          : 'No problem, you can install later from this menu.';
        btn.style.display = 'none';
      });
    };
  }

  if (W.__fofInstall) { arm(W.__fofInstall); }
  else {
    msg.innerHTML = 'Use the manual steps above \\u2014 they work on every phone.';
    W.addEventListener('beforeinstallprompt', function (e) {
      e.preventDefault(); W.__fofInstall = e; arm(e);
    });
  }
})();
</script>
"""


def inject_head():
    """Add the manifest / icon / theme tags. Safe to call on every page."""
    components.html(_HEAD_JS, height=0)


def install_expander():
    """A 'put this on your home screen' card for the sidebar."""
    with st.expander("📲 Install on your phone"):
        st.caption("Opens full screen from your home screen, like a normal app.")
        st.markdown(
            "**iPhone / iPad — Safari**\n"
            "1. Tap the **Share** button (□↑) at the bottom.\n"
            "2. Scroll down and tap **Add to Home Screen**.\n"
            "3. Tap **Add**.\n\n"
            "**Android — Chrome**\n"
            "1. Tap the **⋮** menu, top right.\n"
            "2. Tap **Add to Home screen** (or **Install app**).\n"
            "3. Tap **Install**."
        )
        components.html(_BUTTON_HTML, height=90)
