"""Mobile-first, offline-capable Village Farmer PWA (/farmer, /manifest.json, /sw.js).

Designed for low-end rural Android smartphones on 2G/3G networks:
- Instant Telugu / Hindi / English interface toggle
- Large high-contrast sunlight-readable touch cards
- One-tap browser microphone recording -> Groq Whisper -> RICE Copilot + Verified Fact Card
- Persistent Farm Digital Twin registration + closed-loop 'Log Irrigation' button
- Automatic localStorage offline cache with freshness timestamp when field signal drops
"""

from __future__ import annotations

PWA_MANIFEST = {
    "name": "RICE Village Farm Assistant",
    "short_name": "RICE Farm",
    "start_url": "/farmer",
    "display": "standalone",
    "background_color": "#f4f7f2",
    "theme_color": "#166534",
    "description": "Offline-first agricultural intelligence in Telugu, Hindi & English.",
    "icons": [],
}

SERVICE_WORKER_JS = """
const CACHE_NAME = 'rice-farmer-pwa-v1';
const SHELL = ['/farmer', '/manifest.json'];
self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE_NAME).then((c) => c.addAll(SHELL)));
  self.skipWaiting();
});
self.addEventListener('activate', (e) => {
  e.waitUntil(self.clients.claim());
});
self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET') return;
  const url = new URL(e.request.url);
  if (url.pathname === '/farmer' || url.pathname === '/manifest.json') {
    e.respondWith(
      fetch(e.request).then((r) => {
        const clone = r.clone();
        caches.open(CACHE_NAME).then((c) => c.put(e.request, clone));
        return r;
      }).catch(() => caches.match(e.request))
    );
  }
});
""".strip()

FARMER_PWA_HTML = """<!doctype html>
<html lang="te">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1" />
  <meta name="theme-color" content="#166534" />
  <link rel="manifest" href="/manifest.json" />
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
    @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:0.75} }
    .row2 { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
    label { display:block; font-size:0.84rem; font-weight:700; color:var(--muted); margin:8px 0 4px; }
    input, select, textarea { width:100%; padding:11px; border:1.5px solid var(--border); border-radius:10px; font-size:1rem; background:#fff; }
    .fact-pill { background:var(--soft); border:1.5px solid #86efac; border-radius:12px; padding:10px 12px; margin:8px 0; font-size:0.95rem; font-weight:700; }
    .warn-box { background:var(--warnbg); border:1.5px solid #fcd34d; border-radius:12px; padding:10px 12px; margin:8px 0; font-size:0.9rem; color:#78350f; }
    .status-banner { font-size:0.8rem; text-align:center; padding:6px; border-radius:8px; background:#e2e8f0; color:#334155; }
    .online { background:#dcfce7; color:#166534; }
    .offline { background:#fee2e2; color:#991b1b; }
    .nav-link { color:#dcfce7; font-size:0.78rem; text-decoration:underline; }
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
    <div id="net-banner" class="status-banner online">Online — Live Weather &amp; Advisory Ready</div>

    <!-- 1. VOICE & AI COPILOT -->
    <section class="card">
      <h2 id="t-voice-h">🎤 మాట్లాడి అడగండి (Voice / AI సలహా)</h2>
      <button id="mic-btn" class="big-btn" onclick="toggleMic()">🎤 మాట్లాడటానికి నొక్కండి (Tap to Speak)</button>
      <textarea id="f-q" rows="2" placeholder="ఉదా: ఈ వారం మామిడి తోటకు నీరు పెట్టాలా?"></textarea>
      <button class="big-btn secondary" onclick="askCopilot()" id="t-ask-btn">💬 సమాధానం పొందండి</button>
      <div id="copilot-out" style="margin-top:10px;"></div>
    </section>

    <!-- 2. MY FARM DIGITAL TWIN -->
    <section class="card">
      <h2 id="t-farm-h">🌾 నా పొలం (My Farm Digital Twin)</h2>
      <div id="saved-farm-badge" style="font-size:0.86rem;color:var(--green);font-weight:700;margin-bottom:6px;"></div>
      <div class="row2">
        <div><label id="t-name">పేరు / Name</label><input id="f-name" value="Ravi Kumar" /></div>
        <div><label id="t-village">గ్రామం / Village</label><input id="f-village" value="Nuzvid" /></div>
      </div>
      <div class="row2">
        <div><label id="t-crop">పంట / Crop</label>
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
        <div><label id="t-acres">ఎకరాలు / Acres</label><input id="f-acres" type="number" step="0.5" value="2" /></div>
      </div>
      <button class="big-btn" onclick="saveAndLoadFarm()" id="t-save-btn">✅ పొలం సేవ్ చేసి నేటి సలహా చూడండి</button>
      <div class="row2" style="margin-top:6px;">
        <button class="big-btn secondary" onclick="logWater()" id="t-water-btn">💧 నీరు పెట్టాను (12mm)</button>
        <button class="big-btn secondary" onclick="refreshFarmStatus()" id="t-refresh-btn">🔄 అప్‌డేట్</button>
      </div>
      <div id="farm-out" style="margin-top:12px;"></div>
    </section>
  </main>

  <script>
    if ('serviceWorker' in navigator) { navigator.serviceWorker.register('/sw.js').catch(()=>{}); }
    let LANG = 'te';
    const UI = {
      te: { title:'🌱 RICE రైతు సహాయకుడు', voiceH:'🎤 మాట్లాడి అడగండి (Voice / AI సలహా)', mic:'🎤 మాట్లాడటానికి నొక్కండి (Telugu/Hindi/EN)', ask:'💬 సమాధానం పొందండి', farmH:'🌾 నా పొలం (Farm Digital Twin)', save:'✅ పొలం సేవ్ చేసి నేటి సలహా చూడండి', water:'💧 నీరు పెట్టాను (12mm)', refresh:'🔄 నేటి సలహా' },
      hi: { title:'🌱 RICE किसान सहायक', voiceH:'🎤 बोलकर पूछें (Voice / AI सलाह)', mic:'🎤 बोलने के लिए दबाएँ (हिन्दी/तेलुगु/EN)', ask:'💬 उत्तर प्राप्त करें', farmH:'🌾 मेरा खेत (Farm Digital Twin)', save:'✅ खेत सेव करें और आज की सलाह देखें', water:'💧 सिंचाई दर्ज (12mm)', refresh:'🔄 ताज़ा सलाह' },
      en: { title:'🌱 RICE Village Farmer App', voiceH:'🎤 Speak or Ask (Voice / AI Copilot)', mic:'🎤 Tap to Speak (EN / Telugu / Hindi)', ask:'💬 Get Verified Answer', farmH:'🌾 My Farm Digital Twin', save:'✅ Save Farm & Get Today’s Plan', water:'💧 I Irrigated (12mm)', refresh:'🔄 Refresh Plan' }
    };
    function setLang(l) {
      LANG = l;
      ['te','hi','en'].forEach(k => document.getElementById('lb-'+k).classList.toggle('active', k===l));
      const u = UI[l];
      document.getElementById('t-title').textContent = u.title;
      document.getElementById('t-voice-h').textContent = u.voiceH;
      document.getElementById('mic-btn').textContent = u.mic;
      document.getElementById('t-ask-btn').textContent = u.ask;
      document.getElementById('t-farm-h').textContent = u.farmH;
      document.getElementById('t-save-btn').textContent = u.save;
      document.getElementById('t-water-btn').textContent = u.water;
      document.getElementById('t-refresh-btn').textContent = u.refresh;
    }

    function updateNet() {
      const b = document.getElementById('net-banner');
      if (navigator.onLine) { b.className = 'status-banner online'; b.textContent = 'Online — Live Weather, Soil & Market Intelligence'; }
      else { b.className = 'status-banner offline'; b.textContent = 'Offline Mode — Showing last saved Farm Digital Twin snapshot'; }
    }
    window.addEventListener('online', updateNet); window.addEventListener('offline', updateNet); updateNet();

    // MediaRecorder voice capture -> Groq Whisper
    let mediaRec = null, chunks = [];
    async function toggleMic() {
      const btn = document.getElementById('mic-btn');
      if (mediaRec && mediaRec.state === 'recording') {
        mediaRec.stop(); btn.classList.remove('recording'); btn.textContent = '⏳ Transcribing...';
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        chunks = [];
        mediaRec = new MediaRecorder(stream);
        mediaRec.ondataavailable = e => chunks.push(e.data);
        mediaRec.onstop = async () => {
          stream.getTracks().forEach(t => t.stop());
          const blob = new Blob(chunks, { type: 'audio/webm' });
          const fd = new FormData();
          fd.append('audio', blob, 'farmer_voice.webm');
          fd.append('language', LANG === 'te' ? 'Telugu' : (LANG === 'hi' ? 'Hindi' : 'English'));
          try {
            const res = await fetch('/api/voice/ask', { method: 'POST', body: fd });
            const data = await res.json();
            document.getElementById('f-q').value = data.transcript.text;
            renderCopilot(data.advisory);
          } catch (err) {
            document.getElementById('copilot-out').innerHTML = `<div class="warn-box">Voice error: ${err}</div>`;
          } finally { setLang(LANG); }
        };
        mediaRec.start();
        btn.classList.add('recording');
        btn.textContent = '⏹️ ఆపడానికి నొక్కండి (Tap to Stop)';
      } catch (e) {
        alert('Microphone access unavailable in this browser context. Type your question below instead.');
      }
    }

    function renderCopilot(env) {
      const d = env.data;
      const facts = (d.verified_facts || []).map(f => `<div class="fact-pill">✅ ${f[LANG] || f.value}</div>`).join('');
      const alerts = (d.safety_alerts || []).map(a => `<div class="warn-box">⚠️ ${a}</div>`).join('');
      document.getElementById('copilot-out').innerHTML = `
        ${alerts}${facts}
        <div style="white-space:pre-wrap;font-size:0.94rem;line-height:1.55;margin-top:8px;">${d.answer.replace(/</g,'&lt;')}</div>
      `;
    }

    async function askCopilot() {
      const q = document.getElementById('f-q').value.trim();
      if (!q) return;
      document.getElementById('copilot-out').innerHTML = '<p>⏳ Fetching live farm intelligence...</p>';
      try {
        const res = await fetch('/api/ask', {
          method:'POST', headers:{'Content-Type':'application/json'},
          body: JSON.stringify({ question: q, language: LANG === 'te' ? 'Telugu' : (LANG === 'hi' ? 'Hindi' : 'English') })
        });
        const env = await res.json();
        renderCopilot(env);
      } catch (e) {
        document.getElementById('copilot-out').innerHTML = '<div class="warn-box">Offline — cannot reach live AI Copilot right now. Check your cached farm plan below.</div>';
      }
    }

    function renderFarmStatus(env, fromCache=false) {
      const d = env.data; const cl = d.closed_loop_irrigation; const adv = d.advisory;
      const w = adv.weather_snapshot; const sp = d.spray_window;
      const cacheTag = fromCache ? '<div class="warn-box">📴 Offline Cached Snapshot (saved ' + (localStorage.getItem('rice_cache_time')||'') + ')</div>' : '';
      document.getElementById('saved-farm-badge').textContent = `Farm ID: ${d.farm.farm_id} · ${d.farm.village} · ${d.farm.crop_id} (${d.farm.area_acres} ac)`;
      document.getElementById('farm-out').innerHTML = `
        ${cacheTag}
        <div class="fact-pill">🌡️ ${w.temperature_c}°C · RH ${w.relative_humidity_pct}% · Rain ${w.precipitation_mm} mm</div>
        <div class="fact-pill">💧 ${cl.adjusted_action}<br><small>Verified: ${Math.round(cl.adjusted_water_liters).toLocaleString()} L (${cl.adjusted_net_needed_mm} mm net · Logged 48h: ${cl.farmer_logged_last_48h_mm} mm)</small></div>
        ${sp ? `<div class="fact-pill">💨 Spray Window: ${sp.suitability} (Wind ${sp.wind_speed_kmh} km/h · AQI ${sp.aqi_label || 'N/A'})</div>` : ''}
        <div class="fact-pill">🏪 ${adv.market_summary}</div>
        <div style="font-size:0.9rem;margin-top:8px;">${adv.localized_summary[LANG] || adv.localized_summary.en}</div>
      `;
    }

    async function saveAndLoadFarm() {
      document.getElementById('farm-out').innerHTML = '<p>⏳ Saving Farm Digital Twin & fetching live plan...</p>';
      const existingId = localStorage.getItem('rice_farm_id') || null;
      const res = await fetch('/api/farms', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({
          farm_id: existingId,
          farmer_name: document.getElementById('f-name').value,
          village: document.getElementById('f-village').value,
          crop: document.getElementById('f-crop').value,
          area_acres: parseFloat(document.getElementById('f-acres').value || '2'),
          preferred_language: LANG
        })
      });
      const env = await res.json();
      localStorage.setItem('rice_farm_id', env.data.farm_id);
      await refreshFarmStatus();
    }

    async function refreshFarmStatus() {
      const fid = localStorage.getItem('rice_farm_id');
      if (!fid) { await saveAndLoadFarm(); return; }
      try {
        const res = await fetch('/api/farms/' + encodeURIComponent(fid) + '/status');
        if (!res.ok) { localStorage.removeItem('rice_farm_id'); await saveAndLoadFarm(); return; }
        const env = await res.json();
        localStorage.setItem('rice_last_status', JSON.stringify(env));
        localStorage.setItem('rice_cache_time', new Date().toLocaleString());
        renderFarmStatus(env, false);
      } catch (e) {
        const cached = localStorage.getItem('rice_last_status');
        if (cached) renderFarmStatus(JSON.parse(cached), true);
      }
    }

    async function logWater() {
      const fid = localStorage.getItem('rice_farm_id');
      if (!fid) { alert('Save your farm first.'); return; }
      await fetch('/api/farms/' + encodeURIComponent(fid) + '/events', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({ event_type:'irrigation', quantity:12, unit:'mm', notes:'Farmer tapped irrigated in PWA' })
      });
      await refreshFarmStatus();
    }

    window.addEventListener('DOMContentLoaded', () => {
      const cached = localStorage.getItem('rice_last_status');
      if (cached) renderFarmStatus(JSON.parse(cached), !navigator.onLine);
    });
  </script>
</body>
</html>
"""
