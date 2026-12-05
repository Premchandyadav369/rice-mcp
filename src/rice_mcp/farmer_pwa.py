"""Mobile farmer page (/farmer) with its web-app manifest, icons and service worker.

For low-end Android phones on slow networks:
- Telugu / Hindi / English toggle, large touch targets
- microphone recording -> Groq Whisper -> RICE Copilot
- farm registration, today's plan, one-tap "I irrigated"
- last plan kept in localStorage and shown (marked as old) when there is no signal

Security notes (docs/SECURITY.md):
- The farm's access token returned by `POST /api/farms` is kept in localStorage and sent as
  `Authorization: Bearer` on every farm call. A lost or rejected token is reported to the
  farmer; the page never silently registers a duplicate farm.
- Every value from the server or the LLM goes through `esc()` before it is put in `innerHTML`.
"""

from __future__ import annotations

from importlib import resources

PWA_ICON_FILES = {
    "icon-192.png",
    "icon-512.png",
    "icon-maskable-512.png",
    "apple-touch-icon.png",
}

PWA_MANIFEST = {
    "name": "RICE Village Farm Assistant",
    "short_name": "RICE Farm",
    "id": "/farmer",
    "start_url": "/farmer",
    "scope": "/",
    "display": "standalone",
    "orientation": "portrait",
    "background_color": "#f4f7f2",
    "theme_color": "#166534",
    "lang": "te",
    "description": "Farm advice in Telugu, Hindi and English; keeps the last plan when offline.",
    "icons": [
        {"src": "/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {
            "src": "/icons/icon-maskable-512.png",
            "sizes": "512x512",
            "type": "image/png",
            "purpose": "maskable",
        },
    ],
}


def read_pwa_icon(name: str) -> bytes:
    """Bytes of a packaged icon (src/rice_mcp/static/, built by scripts/make_pwa_icons.py)."""
    if name not in PWA_ICON_FILES:
        raise FileNotFoundError(name)
    return resources.files("rice_mcp").joinpath("static", name).read_bytes()


SERVICE_WORKER_JS = """
const CACHE_NAME = 'rice-farmer-pwa-v2';
const SHELL = ['/farmer', '/manifest.json', '/icons/icon-192.png', '/icons/icon-512.png'];
self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE_NAME).then((c) => c.addAll(SHELL)));
  self.skipWaiting();
});
self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});
self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET') return;
  const url = new URL(e.request.url);
  if (url.origin !== self.location.origin) return;
  // Only the page shell is cached. /api/ responses hold farm data and are never cached here.
  if (url.pathname === '/farmer' || url.pathname === '/manifest.json' || url.pathname.startsWith('/icons/')) {
    e.respondWith(
      fetch(e.request).then((r) => {
        if (r.ok) { const clone = r.clone(); caches.open(CACHE_NAME).then((c) => c.put(e.request, clone)); }
        return r;
      }).catch(() => caches.match(e.request, { ignoreSearch: true }))
    );
  }
});
""".strip()

FARMER_PWA_HTML = r"""<!doctype html>
<html lang="te">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta name="theme-color" content="#166534" />
  <link rel="manifest" href="/manifest.json" />
  <link rel="icon" type="image/png" sizes="192x192" href="/icons/icon-192.png" />
  <link rel="apple-touch-icon" href="/icons/apple-touch-icon.png" />
  <title>RICE Village Farmer App</title>
  <style>
    :root { --bg:#f4f7f2; --card:#ffffff; --ink:#111d13; --muted:#4b5c4e; --green:#166534; --green2:#15803d; --soft:#e8f5ec; --warn:#b45309; --warnbg:#fef3c7; --border:#d7e2d9; }
    * { box-sizing:border-box; }
    body { margin:0; font-family:-apple-system,BlinkMacSystemFont,"Noto Sans Telugu","Noto Sans Devanagari","Segoe UI",sans-serif; background:var(--bg); color:var(--ink); padding-bottom:48px; }
    header { background:var(--green); color:#fff; padding:16px; position:sticky; top:0; z-index:10; box-shadow:0 2px 8px rgba(0,0,0,0.12); }
    .top-row { display:flex; justify-content:space-between; align-items:center; gap:8px; max-width:560px; margin:0 auto; }
    h1 { margin:0; font-size:1.2rem; }
    .lang-bar { display:flex; gap:6px; }
    .lang-btn { background:rgba(255,255,255,0.18); color:#fff; border:1px solid rgba(255,255,255,0.35); border-radius:999px; padding:6px 10px; font-weight:700; font-size:0.82rem; cursor:pointer; }
    .lang-btn.active { background:#fff; color:var(--green); }
    main { max-width:560px; margin:14px auto; padding:0 12px; display:flex; flex-direction:column; gap:14px; }
    .card { background:var(--card); border:1px solid var(--border); border-radius:16px; padding:16px; box-shadow:0 1px 4px rgba(0,0,0,0.04); }
    .card h2 { margin:0 0 10px; font-size:1.05rem; }
    .big-btn { width:100%; padding:14px; border:0; border-radius:12px; background:var(--green2); color:#fff; font-size:1rem; font-weight:800; cursor:pointer; margin-top:10px; }
    .big-btn.secondary { background:var(--soft); color:var(--green); border:2px solid #bbf7d0; }
    .big-btn.recording { background:#dc2626; animation:pulse 1s infinite; }
    .big-btn:disabled { opacity:0.6; }
    @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:0.75} }
    .row2 { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
    label { display:block; font-size:0.84rem; font-weight:700; color:var(--muted); margin:8px 0 4px; }
    input, select, textarea { width:100%; padding:11px; border:1.5px solid var(--border); border-radius:10px; font-size:1rem; background:#fff; }
    .fact-pill { background:var(--soft); border:1.5px solid #86efac; border-radius:12px; padding:10px 12px; margin:8px 0; font-size:0.95rem; font-weight:700; overflow-wrap:anywhere; }
    .warn-box { background:var(--warnbg); border:1.5px solid #fcd34d; border-radius:12px; padding:10px 12px; margin:8px 0; font-size:0.9rem; color:#78350f; overflow-wrap:anywhere; }
    .status-banner { font-size:0.8rem; text-align:center; padding:6px; border-radius:8px; background:#e2e8f0; color:#334155; }
    .online { background:#dcfce7; color:#166534; }
    .offline { background:#fee2e2; color:#991b1b; }
    .nav-link { color:#dcfce7; font-size:0.78rem; text-decoration:underline; }
    .answer { white-space:pre-wrap; font-size:0.94rem; line-height:1.55; margin-top:8px; overflow-wrap:anywhere; }
  </style>
</head>
<body>
  <header>
    <div class="top-row">
      <div>
        <h1 id="t-title">🌱 RICE రైతు సహాయకుడు</h1>
        <a class="nav-link" href="/">Desktop Studio &amp; API</a>
      </div>
      <div class="lang-bar">
        <button class="lang-btn active" onclick="setLang('te')" id="lb-te">తెలుగు</button>
        <button class="lang-btn" onclick="setLang('hi')" id="lb-hi">हिन्दी</button>
        <button class="lang-btn" onclick="setLang('en')" id="lb-en">EN</button>
      </div>
    </div>
  </header>

  <main>
    <div id="net-banner" class="status-banner online">Online</div>

    <!-- 1. VOICE & AI COPILOT -->
    <section class="card">
      <h2 id="t-voice-h">🎤 మాట్లాడి అడగండి (Voice / AI సలహా)</h2>
      <button id="mic-btn" class="big-btn" onclick="toggleMic()">🎤 మాట్లాడటానికి నొక్కండి (Tap to Speak)</button>
      <textarea id="f-q" rows="2" maxlength="1000" placeholder="ఉదా: ఈ వారం మామిడి తోటకు నీరు పెట్టాలా?"></textarea>
      <button class="big-btn secondary" onclick="askCopilot()" id="t-ask-btn">💬 సమాధానం పొందండి</button>
      <div id="copilot-out" style="margin-top:10px;"></div>
    </section>

    <!-- 2. MY FARM -->
    <section class="card">
      <h2 id="t-farm-h">🌾 నా పొలం (My Farm)</h2>
      <div id="saved-farm-badge" style="font-size:0.86rem;color:var(--green);font-weight:700;margin-bottom:6px;"></div>
      <div class="row2">
        <div><label id="t-name" for="f-name">పేరు / Name</label><input id="f-name" maxlength="80" autocomplete="name" placeholder="Ravi Kumar" /></div>
        <div><label id="t-village" for="f-village">గ్రామం / Village</label><input id="f-village" maxlength="80" placeholder="Nuzvid" /></div>
      </div>
      <div class="row2">
        <div><label id="t-crop" for="f-crop">పంట / Crop</label>
          <select id="f-crop">
            <option value="mango" selected>Mango (మామిడి)</option>
            <option value="paddy">Paddy (వరి)</option>
            <option value="chilli">Chilli (మిరప)</option>
            <option value="groundnut">Groundnut (వేరుశనగ)</option>
            <option value="cotton">Cotton (పత్తి)</option>
            <option value="tomato">Tomato (టమాటా)</option>
            <option value="banana">Banana (అరటి)</option>
          </select>
        </div>
        <div><label id="t-acres" for="f-acres">ఎకరాలు / Acres</label><input id="f-acres" type="number" inputmode="decimal" min="0.1" step="0.5" value="2" /></div>
      </div>
      <button class="big-btn" onclick="saveAndLoadFarm()" id="t-save-btn">✅ పొలం సేవ్ చేసి నేటి సలహా చూడండి</button>
      <div class="row2" style="margin-top:6px;">
        <button class="big-btn secondary" onclick="logWater()" id="t-water-btn">💧 నీరు పెట్టాను (12mm)</button>
        <button class="big-btn secondary" onclick="refreshFarmStatus()" id="t-refresh-btn">🔄 అప్‌డేట్</button>
      </div>
      <div id="farm-msg"></div>
      <div id="farm-out" style="margin-top:12px;"></div>
    </section>
  </main>

  <script>
    if ('serviceWorker' in navigator) { navigator.serviceWorker.register('/sw.js').catch(()=>{}); }

    // Every value that comes from the server or the LLM passes through esc() before innerHTML.
    const ESC_MAP = {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;','`':'&#96;'};
    function esc(v) { return String(v === null || v === undefined ? '' : v).replace(/[&<>"'`]/g, c => ESC_MAP[c]); }
    function num(v) { const n = Number(v); return Number.isFinite(n) ? Math.round(n).toLocaleString() : '–'; }

    let LANG = localStorage.getItem('rice_lang') || 'te';
    const LANG_NAME = { te:'Telugu', hi:'Hindi', en:'English' };
    const UI = {
      te: { title:'🌱 RICE రైతు సహాయకుడు', voiceH:'🎤 మాట్లాడి అడగండి (Voice / AI సలహా)', mic:'🎤 మాట్లాడటానికి నొక్కండి', micStop:'⏹️ ఆపడానికి నొక్కండి', ask:'💬 సమాధానం పొందండి', farmH:'🌾 నా పొలం', save:'✅ పొలం సేవ్ చేసి నేటి సలహా చూడండి', water:'💧 నీరు పెట్టాను (12mm)', refresh:'🔄 నేటి సలహా',
            online:'ఆన్‌లైన్', offline:'ఆఫ్‌లైన్ — చివరిగా సేవ్ అయిన సలహా చూపిస్తున్నాం',
            working:'⏳ దయచేసి ఆగండి...', saveFirst:'ముందుగా మీ పొలాన్ని సేవ్ చేయండి.', needNameVillage:'పేరు మరియు గ్రామం రాయండి.',
            lostAccess:'ఈ ఫోన్‌లో పొలం {id} తెరవలేకపోతున్నాం (యాక్సెస్ కీ పోయింది లేదా పొలం తొలగించబడింది). కొత్తగా నమోదు చేయడానికి మళ్లీ సేవ్ నొక్కండి, లేదా మీ క్షేత్ర అధికారిని అడగండి.',
            notSaved:'సేవ్ కాలేదు — నెట్‌వర్క్ లేదు. ఆన్‌లైన్‌లోకి వచ్చాక మళ్లీ ప్రయత్నించండి.', busy:'చాలా అభ్యర్థనలు వచ్చాయి. ఒక నిమిషం ఆగి మళ్లీ ప్రయత్నించండి.',
            waterLogged:'💧 నీటి తడి నమోదైంది.', cached:'📴 {t} నాడు సేవ్ అయిన సలహా. ఇది పాతది కావచ్చు.', noMic:'ఈ బ్రౌజర్‌లో మైక్రోఫోన్ అందుబాటులో లేదు. కింద ప్రశ్న టైప్ చేయండి.',
            noAI:'ప్రస్తుతం AI సలహా అందుబాటులో లేదు.', calc:'లెక్కించినది', logged48:'గత 48 గం. నమోదు' },
      hi: { title:'🌱 RICE किसान सहायक', voiceH:'🎤 बोलकर पूछें (Voice / AI सलाह)', mic:'🎤 बोलने के लिए दबाएँ', micStop:'⏹️ रोकने के लिए दबाएँ', ask:'💬 उत्तर प्राप्त करें', farmH:'🌾 मेरा खेत', save:'✅ खेत सेव करें और आज की सलाह देखें', water:'💧 सिंचाई दर्ज (12mm)', refresh:'🔄 ताज़ा सलाह',
            online:'ऑनलाइन', offline:'ऑफ़लाइन — आख़िरी सेव की गई सलाह दिखा रहे हैं',
            working:'⏳ कृपया प्रतीक्षा करें...', saveFirst:'पहले अपना खेत सेव करें।', needNameVillage:'नाम और गाँव लिखें।',
            lostAccess:'इस फ़ोन से खेत {id} नहीं खुल रहा है (एक्सेस कुंजी खो गई या खेत हटा दिया गया)। नया पंजीकरण करने के लिए फिर से सेव दबाएँ, या अपने क्षेत्र अधिकारी से पूछें।',
            notSaved:'सेव नहीं हुआ — नेटवर्क नहीं है। ऑनलाइन होने पर फिर कोशिश करें।', busy:'बहुत अधिक अनुरोध। एक मिनट रुककर फिर कोशिश करें।',
            waterLogged:'💧 सिंचाई दर्ज हो गई।', cached:'📴 {t} को सेव की गई सलाह। यह पुरानी हो सकती है।', noMic:'इस ब्राउज़र में माइक्रोफ़ोन उपलब्ध नहीं है। नीचे अपना सवाल लिखें।',
            noAI:'अभी AI सलाह उपलब्ध नहीं है।', calc:'गणना', logged48:'पिछले 48 घंटे में दर्ज' },
      en: { title:'🌱 RICE Village Farmer App', voiceH:'🎤 Speak or Ask (Voice / AI Copilot)', mic:'🎤 Tap to Speak', micStop:'⏹️ Tap to Stop', ask:'💬 Get Answer', farmH:'🌾 My Farm', save:'✅ Save Farm & Get Today’s Plan', water:'💧 I Irrigated (12mm)', refresh:'🔄 Refresh Plan',
            online:'Online', offline:'Offline — showing the last saved plan',
            working:'⏳ Please wait...', saveFirst:'Save your farm first.', needNameVillage:'Enter your name and village.',
            lostAccess:'This phone can no longer open farm {id} (its access key was lost or the farm was removed). Tap Save again to register a new farm, or ask your field officer.',
            notSaved:'Not saved — no connection. Try again when you are online.', busy:'Too many requests. Please wait a minute and try again.',
            waterLogged:'💧 Irrigation recorded.', cached:'📴 Plan saved at {t}. It may be out of date.', noMic:'The microphone is not available in this browser. Type your question below.',
            noAI:'AI advice is not available right now.', calc:'Calculated', logged48:'Logged in last 48 h' }
    };
    function T(key, vars) {
      let s = (UI[LANG] && UI[LANG][key]) || UI.en[key] || key;
      Object.keys(vars || {}).forEach(k => { s = s.replace('{' + k + '}', vars[k]); });
      return s;
    }
    function setLang(l) {
      LANG = UI[l] ? l : 'te';
      localStorage.setItem('rice_lang', LANG);
      document.documentElement.lang = LANG;
      ['te','hi','en'].forEach(k => document.getElementById('lb-'+k).classList.toggle('active', k===LANG));
      document.getElementById('t-title').textContent = T('title');
      document.getElementById('t-voice-h').textContent = T('voiceH');
      document.getElementById('mic-btn').textContent = T('mic');
      document.getElementById('t-ask-btn').textContent = T('ask');
      document.getElementById('t-farm-h').textContent = T('farmH');
      document.getElementById('t-save-btn').textContent = T('save');
      document.getElementById('t-water-btn').textContent = T('water');
      document.getElementById('t-refresh-btn').textContent = T('refresh');
      updateNet();
    }

    function updateNet() {
      const b = document.getElementById('net-banner');
      if (navigator.onLine) { b.className = 'status-banner online'; b.textContent = T('online'); }
      else { b.className = 'status-banner offline'; b.textContent = T('offline'); }
    }
    window.addEventListener('online', updateNet); window.addEventListener('offline', updateNet);

    // ---- farm identity kept on this phone ----
    function farmId() { return localStorage.getItem('rice_farm_id'); }
    function farmToken() { return localStorage.getItem('rice_farm_token'); }
    function authHeaders(extra) {
      const h = Object.assign({}, extra || {});
      const t = farmToken();
      if (t) h['Authorization'] = 'Bearer ' + t;
      return h;
    }
    function forgetFarm() {
      ['rice_farm_id','rice_farm_token','rice_last_status','rice_cache_time'].forEach(k => localStorage.removeItem(k));
      document.getElementById('saved-farm-badge').textContent = '';
      document.getElementById('farm-out').innerHTML = '';
    }
    function farmMsg(text, ok) {
      document.getElementById('farm-msg').innerHTML = text ? `<div class="${ok ? 'fact-pill' : 'warn-box'}" role="status">${esc(text)}</div>` : '';
    }
    async function errorText(res) {
      if (res.status === 429) return T('busy');
      try { const j = await res.json(); return typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail); }
      catch (e) { return 'HTTP ' + res.status; }
    }
    function accessLost(res) { return res.status === 401 || res.status === 403 || res.status === 404; }
    function reportLostAccess() {
      const id = farmId() || '';
      forgetFarm();
      farmMsg(T('lostAccess', { id: id }), false);
    }

    // ---- voice: MediaRecorder -> /api/voice/ask (Whisper gets the ISO code te/hi/en) ----
    let mediaRec = null, chunks = [];
    async function toggleMic() {
      const btn = document.getElementById('mic-btn');
      if (mediaRec && mediaRec.state === 'recording') {
        mediaRec.stop(); btn.classList.remove('recording'); btn.textContent = T('working');
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        chunks = [];
        mediaRec = new MediaRecorder(stream);
        mediaRec.ondataavailable = e => chunks.push(e.data);
        mediaRec.onstop = async () => {
          stream.getTracks().forEach(t => t.stop());
          const mime = mediaRec.mimeType || 'audio/webm';
          const ext = mime.includes('mp4') ? 'mp4' : (mime.includes('ogg') ? 'ogg' : 'webm');
          const blob = new Blob(chunks, { type: mime });
          const fd = new FormData();
          fd.append('audio', blob, 'farmer_voice.' + ext);
          fd.append('language', LANG);
          const out = document.getElementById('copilot-out');
          try {
            const res = await fetch('/api/voice/ask', { method: 'POST', body: fd });
            if (!res.ok) { out.innerHTML = `<div class="warn-box">${esc(await errorText(res))}</div>`; return; }
            const data = await res.json();
            document.getElementById('f-q').value = (data.transcript && data.transcript.text) || '';
            renderCopilot(data.advisory);
          } catch (err) {
            out.innerHTML = `<div class="warn-box">${esc(T('notSaved'))}</div>`;
          } finally { setLang(LANG); }
        };
        mediaRec.start();
        btn.classList.add('recording');
        btn.textContent = T('micStop');
      } catch (e) {
        document.getElementById('copilot-out').innerHTML = `<div class="warn-box">${esc(T('noMic'))}</div>`;
      }
    }

    function renderCopilot(env) {
      const out = document.getElementById('copilot-out');
      const d = env && env.data;
      if (!d || typeof d.answer !== 'string') { out.innerHTML = `<div class="warn-box">${esc(T('noAI'))}</div>`; return; }
      const facts = (d.verified_facts || []).map(f => `<div class="fact-pill">📊 ${esc(f[LANG] || f.value)}</div>`).join('');
      const alerts = (d.safety_alerts || []).map(a => `<div class="warn-box">⚠️ ${esc(a)}</div>`).join('');
      const limits = (env.limitations || []).slice(0, 2).map(a => `<div style="font-size:0.8rem;color:var(--muted);">ℹ️ ${esc(a)}</div>`).join('');
      out.innerHTML = `${alerts}${facts}<div class="answer">${esc(d.answer)}</div>${limits}`;
    }

    async function askCopilot() {
      const q = document.getElementById('f-q').value.trim();
      if (!q) return;
      const out = document.getElementById('copilot-out');
      out.innerHTML = `<p>${esc(T('working'))}</p>`;
      try {
        const res = await fetch('/api/ask', {
          method:'POST', headers:{'Content-Type':'application/json'},
          body: JSON.stringify({ question: q, language: LANG_NAME[LANG] })
        });
        if (!res.ok) { out.innerHTML = `<div class="warn-box">${esc(await errorText(res))}</div>`; return; }
        renderCopilot(await res.json());
      } catch (e) {
        out.innerHTML = `<div class="warn-box">${esc(T('notSaved'))}</div>`;
      }
    }

    function renderFarmStatus(env, fromCache) {
      const d = env.data || {}; const cl = d.closed_loop_irrigation || {}; const adv = d.advisory || {};
      const w = adv.weather_snapshot || {}; const sp = d.spray_window; const farm = d.farm || {};
      const summary = (adv.localized_summary || {})[LANG] || (adv.localized_summary || {}).en || '';
      const cacheTag = fromCache ? `<div class="warn-box">${esc(T('cached', { t: localStorage.getItem('rice_cache_time') || '?' }))}</div>` : '';
      const warns = (env.warnings || []).slice(0, 3).map(x => `<div class="warn-box">⚠️ ${esc(x)}</div>`).join('');
      document.getElementById('saved-farm-badge').textContent = `Farm ID: ${farm.farm_id} · ${farm.village} · ${farm.crop_id} (${farm.area_acres} ac)`;
      document.getElementById('farm-out').innerHTML = `
        ${cacheTag}
        <div class="fact-pill">🌡️ ${esc(w.temperature_c)}°C · RH ${esc(w.relative_humidity_pct)}% · Rain ${esc(w.precipitation_mm)} mm</div>
        <div class="fact-pill">💧 ${esc(cl.adjusted_action)}<br><small>${esc(T('calc'))}: ${num(cl.adjusted_water_liters)} L (${esc(cl.adjusted_net_needed_mm)} mm · ${esc(T('logged48'))}: ${esc(cl.farmer_logged_last_48h_mm)} mm)</small></div>
        ${sp ? `<div class="fact-pill">💨 Spray: ${esc(sp.suitability)} (Wind ${esc(sp.wind_speed_kmh)} km/h · AQI ${esc(sp.aqi_label || 'N/A')})</div>` : ''}
        <div class="fact-pill">🏪 ${esc(adv.market_summary)}</div>
        ${warns}
        <div style="font-size:0.9rem;margin-top:8px;">${esc(summary)}</div>
      `;
    }
    function fillFormFromFarm(farm) {
      if (!farm) return;
      if (farm.farmer_name) document.getElementById('f-name').value = farm.farmer_name;
      if (farm.village) document.getElementById('f-village').value = farm.village;
      if (farm.crop_id) document.getElementById('f-crop').value = farm.crop_id;
      if (farm.area_acres) document.getElementById('f-acres').value = farm.area_acres;
    }

    async function saveAndLoadFarm() {
      const name = document.getElementById('f-name').value.trim();
      const village = document.getElementById('f-village').value.trim();
      if (!name || !village) { farmMsg(T('needNameVillage'), false); return; }
      const body = {
        farmer_name: name, village: village,
        crop: document.getElementById('f-crop').value,
        area_acres: parseFloat(document.getElementById('f-acres').value || '2'),
        preferred_language: LANG
      };
      // Update only when this phone holds both the farm ID and its token; otherwise create a new farm.
      if (farmId() && farmToken()) body.farm_id = farmId();
      farmMsg(T('working'), true);
      let res;
      try {
        res = await fetch('/api/farms', { method:'POST', headers: authHeaders({'Content-Type':'application/json'}), body: JSON.stringify(body) });
      } catch (e) { farmMsg(T('notSaved'), false); return; }
      if (!res.ok) {
        if (body.farm_id && accessLost(res)) { reportLostAccess(); return; }
        farmMsg(await errorText(res), false); return;
      }
      const env = await res.json();
      localStorage.setItem('rice_farm_id', env.data.farm_id);
      if (env.access_token) localStorage.setItem('rice_farm_token', env.access_token);
      farmMsg('', true);
      await refreshFarmStatus();
    }

    async function refreshFarmStatus() {
      const fid = farmId();
      if (!fid || !farmToken()) {
        if (fid) { reportLostAccess(); } else { farmMsg(T('saveFirst'), false); }
        return;
      }
      let res;
      try {
        res = await fetch('/api/farms/' + encodeURIComponent(fid) + '/status', { headers: authHeaders() });
      } catch (e) {
        const cached = localStorage.getItem('rice_last_status');
        if (cached) { renderFarmStatus(JSON.parse(cached), true); } else { farmMsg(T('notSaved'), false); }
        return;
      }
      if (accessLost(res)) { reportLostAccess(); return; }
      if (!res.ok) { farmMsg(await errorText(res), false); return; }
      const env = await res.json();
      localStorage.setItem('rice_last_status', JSON.stringify(env));
      localStorage.setItem('rice_cache_time', new Date().toLocaleString());
      renderFarmStatus(env, false);
    }

    async function logWater() {
      const fid = farmId();
      if (!fid || !farmToken()) { farmMsg(T('saveFirst'), false); return; }
      let res;
      try {
        res = await fetch('/api/farms/' + encodeURIComponent(fid) + '/events', {
          method:'POST', headers: authHeaders({'Content-Type':'application/json'}),
          body: JSON.stringify({ event_type:'irrigation', quantity:12, unit:'mm', notes:'Farmer tapped irrigated in PWA' })
        });
      } catch (e) { farmMsg(T('notSaved'), false); return; }
      if (accessLost(res)) { reportLostAccess(); return; }
      if (!res.ok) { farmMsg(await errorText(res), false); return; }
      farmMsg(T('waterLogged'), true);
      await refreshFarmStatus();
    }

    window.addEventListener('DOMContentLoaded', () => {
      setLang(LANG);
      // Re-link from a field officer: /farmer#farm=<id>&token=<token>. The fragment is not sent
      // to the server; it is stored on this phone and removed from the address bar at once.
      const link = new URLSearchParams(location.hash.slice(1));
      if (link.get('farm') && link.get('token')) {
        forgetFarm();
        localStorage.setItem('rice_farm_id', link.get('farm'));
        localStorage.setItem('rice_farm_token', link.get('token'));
        history.replaceState(null, '', location.pathname);
        refreshFarmStatus();
        return;
      }
      const cached = localStorage.getItem('rice_last_status');
      if (cached && farmId()) {
        try {
          const env = JSON.parse(cached);
          fillFormFromFarm(env.data && env.data.farm);
          // Show the saved copy at once (marked as saved), then fetch a live plan if online.
          renderFarmStatus(env, true);
          if (navigator.onLine) refreshFarmStatus();
        } catch (e) { localStorage.removeItem('rice_last_status'); }
      }
    });
  </script>
</body>
</html>
"""
