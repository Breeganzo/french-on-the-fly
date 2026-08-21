"""Make the app installable on a phone home screen.

Streamlit has no hook for editing <head>, so the manifest and icon links are
injected into the parent document from a zero-height component. Streamlit Cloud
frames the app under /~/+/, while a local run serves it at the root, so the
manifest URL is probed at runtime rather than hard-coded.
"""
import json

import streamlit as st
import streamlit.components.v1 as components

from core.config import APP_URL, apk_url

_HEAD_JS = """
<script>
(function () {
  // The browser only reads the manifest of the OUTERMOST document. Streamlit
  // Cloud nests us two deep (component iframe -> app iframe -> page), so
  // window.parent is not enough; we have to walk all the way to window.top.
  // Everything is same-origin, but guard anyway so a local run cannot break.
  var W;
  try { W = window.top.document ? window.top : window.parent; }
  catch (err) { W = window.parent; }
  var doc = W.document;

  if (doc.getElementById('fof-pwa-head')) return;

  var marker = doc.createElement('meta');
  marker.id = 'fof-pwa-head';
  doc.head.appendChild(marker);

  function drop(sel) {
    var old = doc.querySelectorAll(sel);
    for (var i = 0; i < old.length; i++) { old[i].parentNode.removeChild(old[i]); }
  }

  function tag(name, attrs) {
    var el = doc.createElement(name);
    Object.keys(attrs).forEach(function (k) { el.setAttribute(k, attrs[k]); });
    doc.head.appendChild(el);
    return el;
  }

  // Streamlit Cloud paints a "Manage app" button over the bottom-right corner.
  // Clicking it only ever grants the owner anything, but it still invites
  // learners to poke at the hosting console, so take the invitation away.
  // This has to be a stylesheet rule rather than `node.style.display`: Cloud's
  // React shell re-creates the button on reconnects and would undo an inline
  // style. `data-testid` is used because the class name is a build-time hash.
  var hide = doc.createElement('style');
  hide.id = 'fof-hide-cloud-chrome';
  hide.textContent = '[data-testid="manage-app-button"]{display:none !important}';
  doc.head.appendChild(hide);

  // Streamlit Cloud ships its own manifest ("Streamlit", white, its logo). A
  // second <link rel=manifest> is ignored, so the existing one must go first
  // or the installed icon is Streamlit's instead of ours.
  drop('link[rel="manifest"]');
  drop('link[rel="apple-touch-icon"]');
  drop('meta[name="theme-color"]');

  // Candidates cover both a local run and the Cloud's /~/+/ frame prefix.
  var bases = ['/app/static/', '/~/+/app/static/'];
  (function probe(i) {
    if (i >= bases.length) return;
    var base = bases[i];
    W.fetch(base + 'manifest.json', { method: 'GET' })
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
  W.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    W.__fofInstall = e;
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
  // Match inject_head: the install event lives on the outermost window.
  var W;
  try { W = window.top.document ? window.top : window.parent; }
  catch (err) { W = window.parent; }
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


_SHARE_HTML = """
<div style="font-family:system-ui,-apple-system,'Segoe UI',sans-serif">
  <button id="sh" style="width:100%;padding:0.55rem 1rem;background:#fff;
      color:#1d4ed8;border:1.5px solid #1d4ed8;border-radius:10px;
      font-size:0.9rem;font-weight:600;cursor:pointer">
    Share this app
  </button>
  <div id="shmsg" style="font-size:0.82rem;color:#4b5563;margin-top:6px"></div>
</div>
<script>
(function () {
  var b = document.getElementById('sh'), m = document.getElementById('shmsg');
  var url = __URL__, text = 'Learn French in 10 minutes a day \\u2014 French on the Fly';
  b.onclick = function () {
    // navigator.share must run in the iframe that got the user gesture, and it
    // only exists on mobile / HTTPS; clipboard is the universal fallback.
    if (navigator.share) {
      navigator.share({ title: 'French on the Fly', text: text, url: url })
        .then(function () { m.innerHTML = '\\u2705 Shared \\u2014 merci !'; })
        .catch(function () { /* user dismissed the sheet */ });
    } else if (navigator.clipboard) {
      navigator.clipboard.writeText(url).then(function () {
        m.innerHTML = '\\u2705 Link copied \\u2014 paste it anywhere.';
      });
    } else {
      m.innerHTML = url;
    }
  };
})();
</script>
"""


_BANNER_HTML = """
<div id="card" style="display:none;font-family:system-ui,-apple-system,'Segoe UI',sans-serif;
     border:1.5px solid #bfdbfe;background:linear-gradient(180deg,#eff6ff,#f8fbff);
     border-radius:14px;padding:14px 16px">
  <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">
    <div style="font-size:1.7rem;line-height:1">📲</div>
    <div style="flex:1;min-width:190px">
      <div style="font-weight:700;color:#0f2557;font-size:1.02rem">
        Use it like a real app
      </div>
      <div id="sub" style="font-size:0.87rem;color:#475569;margin-top:2px">
        Add French on the Fly to your home screen — full screen, one tap, works on
        Android and iPhone. Free, no app store.
      </div>
    </div>
    <button id="go" style="display:none;padding:0.55rem 1.1rem;background:#1d4ed8;
        color:#fff;border:none;border-radius:10px;font-size:0.92rem;font-weight:600;
        cursor:pointer;white-space:nowrap">Install now</button>
  </div>
</div>
<script>
(function () {
  var card = document.getElementById('card'), go = document.getElementById('go'),
      sub = document.getElementById('sub');
  var W;
  try { W = window.top.document ? window.top : window.parent; }
  catch (err) { W = window.parent; }

  var ua = W.navigator.userAgent;
  var isIOS = /iPad|iPhone|iPod/.test(ua) ||
              (W.navigator.platform === 'MacIntel' && W.navigator.maxTouchPoints > 1);
  var standalone = (W.matchMedia && W.matchMedia('(display-mode: standalone)').matches)
                   || W.navigator.standalone === true;

  // Already installed -> stay hidden, the banner would just be noise.
  if (standalone) return;
  card.style.display = 'block';

  if (isIOS) {
    sub.innerHTML = 'In <b>Safari</b>: tap <b>Share</b> (\\u25a1\\u2191) \\u2192 '
      + '<b>Add to Home Screen</b> \\u2192 <b>Add</b>. Opens full screen, like an app.';
    return;
  }

  function arm(e) {
    go.style.display = 'block';
    go.onclick = function () {
      e.prompt();
      e.userChoice.then(function (c) {
        if (c.outcome === 'accepted') { card.style.display = 'none'; }
      });
    };
  }
  if (W.__fofInstall) { arm(W.__fofInstall); }
  else {
    sub.innerHTML = 'In <b>Chrome</b>: tap the <b>\\u22ee</b> menu \\u2192 '
      + '<b>Install app</b> (or <b>Add to Home screen</b>).';
    W.addEventListener('beforeinstallprompt', function (e) {
      e.preventDefault(); W.__fofInstall = e; arm(e);
    });
  }
})();
</script>
"""


def install_banner():
    """Prominent in-app 'install me' card. Hides itself once the app is installed."""
    components.html(_BANNER_HTML, height=118)


def inject_head():
    """Add the manifest / icon / theme tags. Safe to call on every page."""
    components.html(_HEAD_JS, height=0)


def install_expander():
    """A 'put this on your home screen' card for the sidebar."""
    with st.expander("📲 Get the app"):
        st.caption("Opens full screen from your home screen, like a normal app. "
                   "Free — no App Store or Play Store needed.")

        tab_install, tab_android, tab_share = st.tabs(["📱 Install", "🤖 Android APK", "🔗 Share"])

        with tab_install:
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

        with tab_android:
            url = apk_url()
            if url:
                st.link_button("⬇️ Download the Android APK", url,
                               use_container_width=True)
                st.caption(
                    "Android blocks installs from outside the Play Store by default. "
                    "When it warns you, choose **Settings → Allow from this source**, "
                    "then open the downloaded file again."
                )
            else:
                st.info(
                    "No APK published yet — the **📱 Install** tab gives you the same "
                    "full-screen app on Android today, and it updates automatically."
                )
            st.caption(
                "iPhone has no APK equivalent: Apple only allows installs through the "
                "App Store, so **Add to Home Screen** in Safari is the free route there."
            )

        with tab_share:
            components.html(
                _SHARE_HTML.replace("__URL__", json.dumps(APP_URL)), height=90
            )
            st.code(APP_URL, language=None)

