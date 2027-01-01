// Configure API_BASE if deploying frontend separately on Vercel or Capacitor mobile APK:
// window.RYTHUMITRA_API_BASE is injected automatically inside the Android APK build.
const API_BASE = (window.RYTHUMITRA_API_BASE || "").replace(/\/$/, "");

// --- State ---
let currentFilter = "";
let currentSearch = "";
let currentDays = "";
let currentSort = "newest";
let latestSummary = null;
let lastTransactions = [];
let activeAudio = null;
let activeAudioUrl = null;
let activeSourceNode = null;
let playbackCtx = null;
const sharedAudio = new Audio();
sharedAudio.preload = "auto";
let expenseChartInstance = null;
let cropChartInstance = null;
let profitChartInstance = null;
let mediaRecorder = null;
let recordingChunks = [];
let mediaStream = null;
let audioContext = null;
let analyser = null;
let meterFrameId = null;
let isRecording = false;
let currentBillItems = [];
let currentBillPreviewUrl = null;
let searchDebounceTimer = null;
let latestWeather = null;
let allProfiles = [];
let activeProfile = null;
let activeProfileId = localStorage.getItem("rm_profile") || "farmer";

// Persisted Voice Settings
const prefs = {
  language: localStorage.getItem("rm_lang") || "tenglish",
  voice: localStorage.getItem("rm_voice") || "flux-pavan-te",
  speed: parseFloat(localStorage.getItem("rm_speed") || "1.0"),
  autoSpeak: localStorage.getItem("rm_autospeak") !== "false",
  speakTelugu: localStorage.getItem("rm_speakte") !== "false",
};

// --- DOM Elements ---
const langSelect = document.getElementById("langSelect");
const voiceSettingsBtn = document.getElementById("voiceSettingsBtn");
const voicePopover = document.getElementById("voicePopover");
const voiceSelect = document.getElementById("voiceSelect");
const speedSlider = document.getElementById("speedSlider");
const speedLabel = document.getElementById("speedLabel");
const autoSpeakToggle = document.getElementById("autoSpeakToggle");
const speakTeluguToggle = document.getElementById("speakTeluguToggle");

const orbWrapper = document.getElementById("orbWrapper");
const micBtn = document.getElementById("micBtn");
const mobileMicBtn = document.getElementById("mobileMicBtn");
const mobileMicLabel = document.getElementById("mobileMicLabel");
const micIcon = document.getElementById("micIcon");
const waveformBars = document.getElementById("waveformBars");
const micStatus = document.getElementById("micStatus");
const micHint = document.getElementById("micHint");
const stopAudioBtn = document.getElementById("stopAudioBtn");

const chatForm = document.getElementById("chatForm");
const chatInput = document.getElementById("chatInput");
const quickChips = document.getElementById("quickChips");
const chatFeed = document.getElementById("chatFeed");
const clearChatBtn = document.getElementById("clearChatBtn");
const billFileInput = document.getElementById("billFileInput");

const manualForm = document.getElementById("manualForm");
const seedBtn = document.getElementById("seedBtn");
const shareBtn = document.getElementById("shareBtn");
const printBtn = document.getElementById("printBtn");
const searchInput = document.getElementById("searchInput");
const dateFilterSelect = document.getElementById("dateFilterSelect");
const sortSelect = document.getElementById("sortSelect");
const themeToggleBtn = document.getElementById("themeToggleBtn");
const themeIcon = document.getElementById("themeIcon");
const resetModeBtn = document.getElementById("resetModeBtn");
const budgetForm = document.getElementById("budgetForm");
const budgetInput = document.getElementById("budgetInput");
const toggleQtyHelperBtn = document.getElementById("toggleQtyHelperBtn");
const qtyHelperRow = document.getElementById("qtyHelperRow");
const calcQty = document.getElementById("calcQty");
const calcPrice = document.getElementById("calcPrice");
const calcUnit = document.getElementById("calcUnit");
const calcPreview = document.getElementById("calcPreview");

const billModal = document.getElementById("billModal");
const billModalBody = document.getElementById("billModalBody");
const billTotalLabel = document.getElementById("billTotalLabel");
const saveBillBtn = document.getElementById("saveBillBtn");
const closeBillModal = document.getElementById("closeBillModal");
const cancelBillBtn = document.getElementById("cancelBillBtn");

const editModal = document.getElementById("editModal");
const editForm = document.getElementById("editForm");
const closeEditModal = document.getElementById("closeEditModal");
const cancelEditBtn = document.getElementById("cancelEditBtn");

const toastStack = document.getElementById("toastStack");

// Weather Elements
const weatherSearchForm = document.getElementById("weatherSearchForm");
const weatherCityInput = document.getElementById("weatherCityInput");
const weatherGeoBtn = document.getElementById("weatherGeoBtn");
const weatherSpeakBtn = document.getElementById("weatherSpeakBtn");
const weatherCard = document.getElementById("weatherCard");

// Multi-Mode & Stock Elements
const modeTabs = document.getElementById("modeTabs");
const addCustomModeBtn = document.getElementById("addCustomModeBtn");
const customModeModal = document.getElementById("customModeModal");
const customModeForm = document.getElementById("customModeForm");
const closeCustomModeModal = document.getElementById("closeCustomModeModal");
const cancelCustomModeBtn = document.getElementById("cancelCustomModeBtn");
const cmVoiceFillBtn = document.getElementById("cmVoiceFillBtn");
const cmVoiceFillLabel = document.getElementById("cmVoiceFillLabel");
const cmVoiceStatus = document.getElementById("cmVoiceStatus");
const cmPromptInput = document.getElementById("cmPromptInput");
const cmTextFillBtn = document.getElementById("cmTextFillBtn");
const stockSection = document.getElementById("stockSection");
const toggleAddStockBtn = document.getElementById("toggleAddStockBtn");
const addStockForm = document.getElementById("addStockForm");
const stockGrid = document.getElementById("stockGrid");

// --- Quick Chips per Language ---
const CHIP_SETS = {
  telugu: [
    { label: "+ యూరియా ₹3,000", text: "ఈరోజు ఎరువులకు 3000 రూపాయలు ఖర్చు పెట్టాను" },
    { label: "+ వరి అమ్మకం 10 క్విం.", text: "10 quintals vari ammanu, quintal ki 2200 rupees" },
    { label: "+ మిర్చి నష్టం ₹3,000", text: "వర్షం వల్ల మిర్చి పంటకు 3000 రూపాయలు నష్టం" },
    { label: "? మొక్కజొన్న వేయొచ్చా?", text: "ఈరోజు మొక్కజొన్న పంట వేయడానికి వాతావరణం అనుకూలంగా ఉందా?" },
    { label: "? మొత్తం అంచనా", text: "నా మొత్తం ఖర్చు, అమ్మకాలు, అంచనా ఆదాయం ఎంత?" },
  ],
  tenglish: [
    { label: "+ Urea ₹3,000", text: "Paddy urea ki 3000 pettanu" },
    { label: "+ Paddy Sale 10q", text: "10 quintals vari ammanu, quintal ki 2200 rupees" },
    { label: "+ Chilli Loss ₹3,000", text: "Varsham valla Chilli ki 3000 nashtam" },
    { label: "? Corn veyocha?", text: "Is it ok for adding corn crops today?" },
    { label: "? Est. Profit", text: "Na total kharchu, ammakalu, mariyu net income entha?" },
  ],
  english: [
    { label: "+ Fertilizer ₹3,000", text: "Spent 3000 on paddy fertilizers today" },
    { label: "+ Paddy Sale 10q", text: "Sold 10 quintals paddy at 2200 per quintal" },
    { label: "+ Crop Loss ₹3,000", text: "Rain damaged chilli crop, loss 3000 rupees" },
    { label: "? Sow Corn today?", text: "Is it ok for adding corn crops today?" },
    { label: "? Total Summary", text: "What are my total expenses, sales, and estimated net income?" },
  ],
};

// --- Utilities ---
function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatINR(value) {
  const num = Number(value || 0);
  const abs = Math.abs(num).toLocaleString("en-IN", { maximumFractionDigits: 0 });
  return num < 0 ? `-₹${abs}` : `₹${abs}`;
}

function animateNumber(el, targetValue) {
  const end = Number(targetValue || 0);
  const start = Number(el.dataset.val || 0);
  if (Math.abs(end - start) < 1) {
    el.textContent = formatINR(end);
    el.dataset.val = String(end);
    return;
  }
  const duration = 380;
  const startTime = performance.now();
  function tick(now) {
    const progress = Math.min((now - startTime) / duration, 1);
    const eased = 1 - Math.pow(1 - progress, 3);
    const current = start + (end - start) * eased;
    el.textContent = formatINR(Math.round(current));
    if (progress < 1) {
      requestAnimationFrame(tick);
    } else {
      el.textContent = formatINR(end);
      el.dataset.val = String(end);
    }
  }
  requestAnimationFrame(tick);
}

function showToast(message, { type = "info", actionLabel = null, onAction = null, duration = 4200 } = {}) {
  const el = document.createElement("div");
  el.className = `toast ${type === "error" ? "error" : ""}`;
  el.innerHTML = `<span>${escapeHtml(message)}</span>`;
  if (actionLabel && onAction) {
    const btn = document.createElement("button");
    btn.className = "toast-action";
    btn.type = "button";
    btn.textContent = actionLabel;
    btn.onclick = () => {
      onAction();
      el.remove();
    };
    el.appendChild(btn);
  }
  toastStack.appendChild(el);
  setTimeout(() => {
    if (el.isConnected) el.remove();
  }, duration);
}

// --- Orb & Voice UI State ---
function setOrbState(state, statusLabel = null, hintText = null) {
  orbWrapper.classList.remove("listening", "thinking", "speaking");
  mobileMicBtn.classList.remove("listening");
  micStatus.classList.remove("ready", "listening", "thinking", "speaking");

  if (state === "listening") {
    orbWrapper.classList.add("listening");
    mobileMicBtn.classList.add("listening");
    micStatus.classList.add("listening");
    micStatus.textContent = statusLabel || "Listening...";
    micHint.textContent = hintText || "Tap again when you finish speaking";
    mobileMicLabel.textContent = "Tap to Stop";
    micIcon.classList.add("hidden");
    waveformBars.classList.remove("hidden");
    stopAudioBtn.classList.add("hidden");
  } else if (state === "thinking") {
    orbWrapper.classList.add("thinking");
    micStatus.classList.add("thinking");
    micStatus.textContent = statusLabel || "Understanding...";
    micHint.textContent = hintText || "Processing with Deepgram & Gemini";
    mobileMicLabel.textContent = "Thinking...";
    micIcon.classList.remove("hidden");
    waveformBars.classList.add("hidden");
    stopAudioBtn.classList.add("hidden");
  } else if (state === "speaking") {
    orbWrapper.classList.add("speaking");
    micStatus.classList.add("speaking");
    micStatus.textContent = statusLabel || "Speaking Telugu...";
    micHint.textContent = hintText || "Playing Deepgram Flux reply";
    mobileMicLabel.textContent = "Tap to Speak";
    micIcon.classList.add("hidden");
    waveformBars.classList.remove("hidden");
    stopAudioBtn.classList.remove("hidden");
  } else {
    micStatus.classList.add("ready");
    micStatus.textContent = statusLabel || "Ready to listen";
    micHint.textContent = hintText || "Tap mic & speak in Telugu, Tenglish, or English";
    mobileMicLabel.textContent = "Tap to Speak";
    micIcon.classList.remove("hidden");
    waveformBars.classList.add("hidden");
    stopAudioBtn.classList.add("hidden");
    resetWaveformBars();
  }
}

function resetWaveformBars() {
  waveformBars.querySelectorAll("span").forEach((bar) => {
    bar.style.height = "";
  });
}

// --- Bulletproof Audio Playback (Blob URL + Web Audio Fallback + Autoplay Unlock) ---
function unlockAudioPlayback() {
  try {
    if (!playbackCtx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (AC) playbackCtx = new AC();
    }
    if (playbackCtx && playbackCtx.state === "suspended") {
      playbackCtx.resume().catch(() => {});
    }
  } catch (_) {
    // Optional Web Audio unlock
  }
}

function base64ToUint8Array(base64) {
  const clean = base64.includes(",") ? base64.split(",")[1] : base64;
  const bin = atob(clean);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  return bytes;
}

function stopSpeaking() {
  if (activeAudio) {
    activeAudio.pause();
    activeAudio.removeAttribute("src");
    activeAudio = null;
  }
  if (activeAudioUrl) {
    URL.revokeObjectURL(activeAudioUrl);
    activeAudioUrl = null;
  }
  if (activeSourceNode) {
    try { activeSourceNode.stop(); } catch (_) {}
    activeSourceNode = null;
  }
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  if (!isRecording) setOrbState("ready");
}

async function playViaWebAudio(bytes) {
  unlockAudioPlayback();
  if (!playbackCtx) return false;
  try {
    if (playbackCtx.state === "suspended") await playbackCtx.resume();
    const copy = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
    const decoded = await playbackCtx.decodeAudioData(copy);
    const src = playbackCtx.createBufferSource();
    src.buffer = decoded;
    src.connect(playbackCtx.destination);
    activeSourceNode = src;
    setOrbState("speaking");
    src.onended = () => {
      if (activeSourceNode === src) {
        activeSourceNode = null;
        if (!isRecording) setOrbState("ready");
      }
    };
    src.start(0);
    return true;
  } catch (err) {
    console.warn("[RythuMitra Audio] Web Audio decode failed:", err);
    return false;
  }
}

function speakText(text, language, audioBase64 = null, forcePlay = false) {
  if (!prefs.autoSpeak && !forcePlay) return;
  stopSpeaking();

  if (audioBase64) {
    let bytes;
    try {
      bytes = base64ToUint8Array(audioBase64);
    } catch (err) {
      console.warn("[RythuMitra Audio] Invalid base64 audio:", err);
      bytes = null;
    }

    if (bytes && bytes.length > 0) {
      const mime = audioBase64.startsWith("UklGR") ? "audio/wav" : "audio/mpeg";
      const blob = new Blob([bytes], { type: mime });
      const url = URL.createObjectURL(blob);
      activeAudioUrl = url;
      activeAudio = sharedAudio;
      sharedAudio.src = url;
      sharedAudio.currentTime = 0;
      setOrbState("speaking");

      sharedAudio.onended = () => {
        if (activeAudio === sharedAudio) {
          if (activeAudioUrl) { URL.revokeObjectURL(activeAudioUrl); activeAudioUrl = null; }
          activeAudio = null;
          if (!isRecording) setOrbState("ready");
        }
      };

      sharedAudio.onerror = async () => {
        console.warn("[RythuMitra Audio] HTMLAudio failed, trying Web Audio fallback...");
        if (activeAudioUrl) { URL.revokeObjectURL(activeAudioUrl); activeAudioUrl = null; }
        activeAudio = null;
        const ok = await playViaWebAudio(bytes);
        if (!ok) {
          if (!isRecording) setOrbState("ready");
          showToast("Audio couldn't play in this browser tab — try Replay Voice or open in Chrome/Edge.", { type: "error" });
        }
      };

      const playPromise = sharedAudio.play();
      if (playPromise && typeof playPromise.catch === "function") {
        playPromise.catch(async (err) => {
          console.warn("[RythuMitra Audio] play() rejected:", err);
          if (activeAudioUrl) { URL.revokeObjectURL(activeAudioUrl); activeAudioUrl = null; }
          activeAudio = null;
          const ok = await playViaWebAudio(bytes);
          if (!ok) {
            if (!isRecording) setOrbState("ready");
            showToast("Voice ready — tap 'Replay Voice' to play audio.", { duration: 5000 });
          }
        });
      }
      return;
    }
  }

  if (!("speechSynthesis" in window) || !text) {
    if (!isRecording) setOrbState("ready");
    return;
  }
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = language === "telugu" ? "te-IN" : "en-IN";
  utter.rate = prefs.speed || 1.0;
  utter.onstart = () => setOrbState("speaking", "Speaking...", "Browser voice fallback");
  utter.onend = () => { if (!isRecording) setOrbState("ready"); };
  utter.onerror = () => { if (!isRecording) setOrbState("ready"); };
  window.speechSynthesis.speak(utter);
}

// --- Chat Feed & Receipt Cards ---
function scrollChatToBottom() {
  chatFeed.scrollTop = chatFeed.scrollHeight;
}

function appendUserBubble(text, sourceLabel = "Typed") {
  const wrap = document.createElement("div");
  wrap.className = "chat-msg user";
  wrap.innerHTML = `
    <div class="msg-avatar">You</div>
    <div class="msg-body">
      <div class="msg-meta">${escapeHtml(sourceLabel)}</div>
      <p class="msg-text">${escapeHtml(text)}</p>
    </div>`;
  chatFeed.appendChild(wrap);
  scrollChatToBottom();
}

function buildReceiptHtml(tx, extractedData = null, isPending = false) {
  const typeClass = tx.tx_type || "expense";
  let title = `${tx.category} • ${tx.crop}`;
  let sub = tx.description || "";
  if (typeClass === "sale" && extractedData && extractedData.quantity && extractedData.price_per_unit) {
    const qty = extractedData.quantity;
    const unit = extractedData.unit || "units";
    sub = `${qty} ${unit} × ₹${Number(extractedData.price_per_unit).toLocaleString("en-IN")} = ${formatINR(tx.amount)}`;
  } else if (typeClass === "loss") {
    sub = `${sub ? sub + " • " : ""}Farmer-reported (excluded from net estimate)`;
  }

  if (isPending) {
    return `
      <div class="receipt-card confirm">
        <div class="receipt-left">
          <span class="receipt-title">Confirm large ${escapeHtml(typeClass)}: ${escapeHtml(title)}</span>
          <span class="receipt-sub">${escapeHtml(sub)}</span>
        </div>
        <div class="receipt-right">
          <strong class="receipt-amount tabular">${formatINR(tx.amount)}</strong>
          <button class="mini-btn confirm-yes" type="button">Confirm Save</button>
          <button class="mini-btn danger confirm-no" type="button">Cancel</button>
        </div>
      </div>`;
  }

  return `
    <div class="receipt-card ${escapeHtml(typeClass)}">
      <div class="receipt-left">
        <span class="receipt-title">${typeClass === "loss" ? "Reported Crop Loss (Separate)" : escapeHtml(title)}</span>
        <span class="receipt-sub">${escapeHtml(sub || title)}</span>
      </div>
      <div class="receipt-right">
        <strong class="receipt-amount tabular">${formatINR(tx.amount)}</strong>
        ${tx.id ? `<button class="mini-btn receipt-edit" type="button">Edit</button><button class="mini-btn danger receipt-undo" type="button">Undo</button>` : ""}
      </div>
    </div>`;
}

function appendBotBubble(data, originalText = "") {
  const wrap = document.createElement("div");
  wrap.className = "chat-msg bot";
  const replyTe = data.reply_telugu || data.reply_text || "";
  const replyTen = data.reply_tenglish || data.reply_text || "";
  const showTeFirst = prefs.language === "telugu" || prefs.language === "tenglish";

  let receiptBlock = "";
  if (data.needs_confirmation && data.pending_transaction) {
    receiptBlock = buildReceiptHtml(data.pending_transaction, data.extracted_data, true);
  } else if (data.saved_transaction) {
    receiptBlock = buildReceiptHtml(data.saved_transaction, data.extracted_data, false);
  }
  if (data.updated_stock) {
    const st = data.updated_stock;
    receiptBlock += `
      <div class="receipt-card ${st.is_low ? "loss" : ""}">
        <div class="receipt-left">
          <span class="receipt-title">Stock Updated: ${escapeHtml(st.item_name)} (${escapeHtml(st.site_or_group)})</span>
          <span class="receipt-sub">In: ${st.quantity_in} • Used: ${st.quantity_used}${st.is_low ? " • LOW STOCK!" : ""}</span>
        </div>
        <div class="receipt-right">
          <strong class="receipt-amount tabular">${st.remaining} ${escapeHtml(st.unit)}</strong>
        </div>
      </div>`;
  }

  wrap.innerHTML = `
    <div class="msg-avatar">RM</div>
    <div class="msg-body">
      ${showTeFirst ? `<p class="msg-te telugu">${escapeHtml(replyTe)}</p>` : ""}
      <p class="${showTeFirst ? "msg-ten" : "msg-te"}">${escapeHtml(replyTen)}</p>
      ${receiptBlock}
      <div class="msg-actions">
        <button class="mini-btn replay-btn" type="button">🔊 Replay Voice</button>
      </div>
    </div>`;

  // Wire replay button (fetches & caches audio if not yet loaded)
  wrap.querySelector(".replay-btn").addEventListener("click", () => {
    fetchAndPlayTTS(data, { forcePlay: true });
  });

  // Wire receipt Edit & Undo buttons
  if (data.saved_transaction && data.saved_transaction.id) {
    const tx = data.saved_transaction;
    const undoBtn = wrap.querySelector(".receipt-undo");
    const editBtn = wrap.querySelector(".receipt-edit");
    if (undoBtn) {
      undoBtn.addEventListener("click", async () => {
        await deleteTx(tx.id, false);
        undoBtn.disabled = true;
        undoBtn.textContent = "Removed";
      });
    }
    if (editBtn) {
      editBtn.addEventListener("click", () => openEditModal(tx));
    }
  }

  // Wire large-amount confirmation buttons
  if (data.needs_confirmation && data.pending_transaction) {
    const yesBtn = wrap.querySelector(".confirm-yes");
    const noBtn = wrap.querySelector(".confirm-no");
    const card = wrap.querySelector(".receipt-card");
    if (yesBtn) {
      yesBtn.addEventListener("click", async () => {
        card.innerHTML = `<span class="receipt-sub">Saving confirmed record...</span>`;
        await sendToAssistant(originalText, { confirmed: true, skipUserBubble: true });
        card.remove();
      });
    }
    if (noBtn) {
      noBtn.addEventListener("click", () => {
        card.innerHTML = `<span class="receipt-sub">Cancelled — record was not saved.</span>`;
      });
    }
  }

  chatFeed.appendChild(wrap);
  scrollChatToBottom();
}

async function fetchAndPlayTTS(data, { forcePlay = false } = {}) {
  if (forcePlay) unlockAudioPlayback();
  const language = prefs.language;
  const speakStr =
    prefs.speakTelugu || language === "telugu"
      ? data.reply_telugu || data.reply_text
      : data.reply_text;
  const speakLang = prefs.speakTelugu || language === "telugu" ? "telugu" : language;

  if (data.audio_base64) {
    speakText(speakStr, speakLang, data.audio_base64, forcePlay);
    return;
  }
  if (!speakStr || (!prefs.autoSpeak && !forcePlay)) return;

  try {
    const res = await fetch(`${API_BASE}/api/tts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text: speakStr,
        language: speakLang,
        voice: prefs.voice,
        speed: prefs.speed,
      }),
    });
    if (!res.ok) {
    const errText = await res.text().catch(() => "");
    console.warn("[RythuMitra Audio] /api/tts failed:", res.status, errText);
    speakText(speakStr, speakLang, null, forcePlay);
    return;
  }
    const ttsData = await res.json();
    if (ttsData.audio_base64) {
      data.audio_base64 = ttsData.audio_base64; // cache on bubble for instant replay
      speakText(speakStr, speakLang, ttsData.audio_base64, forcePlay);
    } else {
      speakText(speakStr, speakLang, null, forcePlay);
    }
  } catch (_) {
    speakText(speakStr, speakLang, null, forcePlay);
  }
}

// --- Assistant API (Instant Text + Non-Blocking Parallel Voice) ---
async function sendToAssistant(text, { sourceLabel = "Typed", confirmed = false, skipUserBubble = false } = {}) {
  unlockAudioPlayback();
  const language = prefs.language;
  if (!skipUserBubble) appendUserBubble(text, sourceLabel);
  setOrbState("thinking");

  try {
    const savedCity = localStorage.getItem("rm_weather_city") || null;
    const savedLat = localStorage.getItem("rm_weather_lat");
    const savedLon = localStorage.getItem("rm_weather_lon");
    const res = await fetch(`${API_BASE}/api/assistant`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        language,
        profile_id: activeProfileId,
        voice: prefs.voice,
        speed: prefs.speed,
        speak_telugu: prefs.speakTelugu,
        confirmed,
        include_audio: false,
        weather_city: savedCity,
        weather_lat: savedLat ? parseFloat(savedLat) : null,
        weather_lon: savedLon ? parseFloat(savedLon) : null,
      }),
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || `Server error (${res.status})`);
    }
    const data = await res.json();
    appendBotBubble(data, text);
    setOrbState("ready");

    if (data.saved_transaction) {
      const tx = data.saved_transaction;
      showToast(`Saved ${tx.tx_type}: ${formatINR(tx.amount)} (${tx.crop})`, {
        actionLabel: "Undo",
        onAction: () => deleteTx(tx.id, false),
      });
    }

    // Run TTS synthesis and dashboard refresh in parallel for snappy feel
    const ttsPromise = fetchAndPlayTTS(data);
    await Promise.all([refreshDashboard(), ttsPromise]);
    if (!activeAudio && !isRecording) setOrbState("ready");
  } catch (err) {
    setOrbState("ready", "Error");
    showToast(err.message || "Could not reach backend server.", { type: "error" });
  }
}

// --- Real MediaRecorder -> Deepgram Nova-3 (/api/voice) with Browser Fallback ---
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let browserRec = null;

function startWaveformMeter(stream) {
  try {
    audioContext = new (window.AudioContext || window.webkitAudioContext)();
    const source = audioContext.createMediaStreamSource(stream);
    analyser = audioContext.createAnalyser();
    analyser.fftSize = 32;
    source.connect(analyser);
    const dataArray = new Uint8Array(analyser.frequencyBinCount);
    const bars = waveformBars.querySelectorAll("span");

    function update() {
      if (!isRecording || !analyser) return;
      analyser.getByteFrequencyData(dataArray);
      bars.forEach((bar, i) => {
        const val = dataArray[i] || 0;
        const height = Math.max(7, Math.min(30, Math.round((val / 255) * 32)));
        bar.style.height = `${height}px`;
      });
      meterFrameId = requestAnimationFrame(update);
    }
    update();
  } catch (_) {
    // Live meter optional
  }
}

function cleanupMicStream() {
  if (meterFrameId) {
    cancelAnimationFrame(meterFrameId);
    meterFrameId = null;
  }
  if (audioContext) {
    audioContext.close().catch(() => {});
    audioContext = null;
  }
  analyser = null;
  if (mediaStream) {
    mediaStream.getTracks().forEach((t) => t.stop());
    mediaStream = null;
  }
}

function audioExtensionForBlob(blob) {
  const mime = (blob && blob.type ? blob.type : "").toLowerCase();
  if (mime.includes("mp4") || mime.includes("m4a") || mime.includes("aac")) return "m4a";
  if (mime.includes("ogg")) return "ogg";
  if (mime.includes("wav")) return "wav";
  return "webm";
}

async function uploadVoiceBlob(blob) {
  setOrbState("thinking", "Transcribing...", "Deepgram Nova-3 listening");
  const formData = new FormData();
  formData.append("audio", blob, `recording.${audioExtensionForBlob(blob)}`);
  formData.append("language", prefs.language);
  formData.append("profile_id", activeProfileId);
  formData.append("voice", prefs.voice);
  formData.append("speed", String(prefs.speed));
  formData.append("speak_telugu", String(prefs.speakTelugu));
  formData.append("include_audio", "false");
  const savedCity = localStorage.getItem("rm_weather_city");
  const savedLat = localStorage.getItem("rm_weather_lat");
  const savedLon = localStorage.getItem("rm_weather_lon");
  if (savedCity) formData.append("weather_city", savedCity);
  else if (savedLat && savedLon) {
    formData.append("weather_lat", savedLat);
    formData.append("weather_lon", savedLon);
  }

  try {
    const res = await fetch(`${API_BASE}/api/voice`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || "Could not transcribe audio.");
    }
    const payload = await res.json();
    const transcript = payload.transcript || "";
    const assistant = payload.assistant || {};

    appendUserBubble(transcript, "🎙 Deepgram Nova-3");
    appendBotBubble(assistant, transcript);
    setOrbState("ready");

    if (assistant.saved_transaction) {
      const tx = assistant.saved_transaction;
      showToast(`Saved ${tx.tx_type}: ${formatINR(tx.amount)} (${tx.crop})`, {
        actionLabel: "Undo",
        onAction: () => deleteTx(tx.id, false),
      });
    }

    const ttsPromise = fetchAndPlayTTS(assistant);
    await Promise.all([refreshDashboard(), ttsPromise]);
    if (!activeAudio && !isRecording) setOrbState("ready");
  } catch (err) {
    setOrbState("ready", "Voice Error");
    showToast(err.message || "Voice upload failed — try typing or speaking clearly.", { type: "error" });
  }
}

function startBrowserSpeechFallback() {
  if (!SpeechRecognition) {
    showToast("Microphone unavailable in this browser. Please type or use Chrome/Edge.", { type: "error" });
    return;
  }
  browserRec = new SpeechRecognition();
  browserRec.interimResults = false;
  browserRec.maxAlternatives = 1;
  browserRec.lang = prefs.language === "telugu" ? "te-IN" : "en-IN";
  browserRec.onstart = () => {
    isRecording = true;
    setOrbState("listening", "Listening (Browser)...", "Speak now");
  };
  browserRec.onend = () => {
    isRecording = false;
    setOrbState("ready");
  };
  browserRec.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    sendToAssistant(transcript, { sourceLabel: "🎙 Browser Mic" });
  };
  browserRec.onerror = () => {
    isRecording = false;
    setOrbState("ready", "Mic Error");
  };
  browserRec.start();
}

async function toggleMicRecording() {
  unlockAudioPlayback();
  stopSpeaking();

  if (isRecording) {
    isRecording = false;
    if (mediaRecorder && mediaRecorder.state !== "inactive") {
      mediaRecorder.stop();
    } else if (browserRec) {
      browserRec.stop();
    }
    return;
  }

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === "undefined") {
    startBrowserSpeechFallback();
    return;
  }

  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });
    const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : MediaRecorder.isTypeSupported("audio/webm")
      ? "audio/webm"
      : "";
    const recorderOpts = mimeType
      ? { mimeType, audioBitsPerSecond: 32000 }
      : { audioBitsPerSecond: 32000 };
    recordingChunks = [];
    mediaRecorder = new MediaRecorder(mediaStream, recorderOpts);

    mediaRecorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) recordingChunks.push(e.data);
    };

    mediaRecorder.onstop = async () => {
      const blobType = mediaRecorder.mimeType || "audio/webm";
      const audioBlob = new Blob(recordingChunks, { type: blobType });
      cleanupMicStream();
      if (audioBlob.size < 400) {
        setOrbState("ready", "Too short");
        return;
      }
      await uploadVoiceBlob(audioBlob);
    };

    isRecording = true;
    mediaRecorder.start();
    setOrbState("listening");
    startWaveformMeter(mediaStream);
  } catch (err) {
    cleanupMicStream();
    startBrowserSpeechFallback();
  }
}

// --- Multimodal Bill / Diary Scanner ---
function openBillModal() {
  billModal.classList.remove("hidden");
}

function closeBillModalFn() {
  billModal.classList.add("hidden");
  billFileInput.value = "";
  if (currentBillPreviewUrl) {
    URL.revokeObjectURL(currentBillPreviewUrl);
    currentBillPreviewUrl = null;
  }
}

function updateBillTotal() {
  const checked = currentBillItems.filter((i) => i.selected && Number(i.amount) > 0);
  const total = checked.reduce((acc, i) => acc + Number(i.amount), 0);
  billTotalLabel.textContent = `Selected: ${checked.length} items • ${formatINR(total)}`;
  saveBillBtn.disabled = checked.length === 0;
}

function renderBillScanResult(data, previewUrl) {
  const defaultEntity = (activeProfile && activeProfile.default_entity) || "General";
  const billCats = (activeProfile && activeProfile.categories) || ["Fertilizer", "Seeds", "Labor", "General"];
  currentBillItems = (data.items || []).map((item) => ({
    selected: true,
    tx_type: item.tx_type || "expense",
    category: mapBackendCategory(item.category),
    crop: item.crop_name || defaultEntity,
    amount: Number(item.amount || 0),
    description: item.description || "",
  }));

  const headerHtml = `
    <div class="bill-preview">
      <img src="${previewUrl}" alt="Uploaded bill preview" />
      <div>
        <strong>${escapeHtml(data.vendor || "Scanned Bill / Invoice")}</strong>
        <p class="card-sub">${escapeHtml(data.date || "Detected by Gemini Vision")}</p>
        <p class="msg-ten" style="margin-top:6px;">${escapeHtml(prefs.language === "telugu" ? data.reply_telugu : data.reply_tenglish)}</p>
      </div>
    </div>`;

  if (currentBillItems.length === 0) {
    billModalBody.innerHTML = `${headerHtml}<p class="empty-state">No readable line items found. Try taking a clearer, well-lit photo.</p>`;
    updateBillTotal();
    return;
  }

  const listWrap = document.createElement("div");
  listWrap.className = "bill-items-list";

  currentBillItems.forEach((item, idx) => {
    const row = document.createElement("div");
    row.className = "bill-row";
    const opts = billCats.includes(item.category) ? billCats : [item.category, ...billCats];
    row.innerHTML = `
      <input type="checkbox" checked data-idx="${idx}" />
      <input type="text" value="${escapeHtml(item.description)}" data-field="description" data-idx="${idx}" placeholder="Description" />
      <select data-field="category" data-idx="${idx}">
        ${opts
          .map((c) => `<option value="${escapeHtml(c)}" ${c === item.category ? "selected" : ""}>${escapeHtml(c)}</option>`)
          .join("")}
      </select>
      <input type="number" min="1" step="any" value="${item.amount}" data-field="amount" data-idx="${idx}" />`;
    listWrap.appendChild(row);
  });

  billModalBody.innerHTML = headerHtml;
  billModalBody.appendChild(listWrap);

  listWrap.addEventListener("input", (e) => {
    const idx = Number(e.target.dataset.idx);
    if (Number.isNaN(idx)) return;
    if (e.target.type === "checkbox") {
      currentBillItems[idx].selected = e.target.checked;
    } else if (e.target.dataset.field === "amount") {
      currentBillItems[idx].amount = parseFloat(e.target.value) || 0;
    } else if (e.target.dataset.field) {
      currentBillItems[idx][e.target.dataset.field] = e.target.value;
    }
    updateBillTotal();
  });

  updateBillTotal();
}

function mapBackendCategory(cat) {
  const raw = String(cat || "").trim().toLowerCase();
  const map = {
    fertilizers: "Fertilizer",
    seeds: "Seeds",
    labour: "Labor",
    irrigation: "Irrigation",
    transportation: "Transport",
    cement: "Cement",
    bricks: "Bricks",
    steel: "Steel",
    sand: "Sand",
    paint: "Paint",
    tiles: "Tiles",
    machinery: "Machinery",
    stock: "Wholesale Stock",
    rent: "Rent",
    electricity: "Electricity",
    staff: "Staff Salary",
    packaging: "Packaging",
    other: "General",
  };
  if (map[raw]) return map[raw];
  if (activeProfile && activeProfile.categories) {
    const match = activeProfile.categories.find((c) => c.toLowerCase() === raw);
    if (match) return match;
  }
  return raw ? raw.charAt(0).toUpperCase() + raw.slice(1) : "General";
}

billFileInput.addEventListener("change", async (e) => {
  const file = e.target.files && e.target.files[0];
  if (!file) return;

  currentBillPreviewUrl = URL.createObjectURL(file);
  saveBillBtn.disabled = true;
  billTotalLabel.textContent = "Scanning photo...";
  billModalBody.innerHTML = `
    <div class="scanning-box">
      <div class="spinner"></div>
      <span>Reading bill items with Gemini Multimodal Vision...</span>
    </div>`;
  openBillModal();

  try {
    const formData = new FormData();
    formData.append("image", file);
    formData.append("profile", activeProfileId);
    const res = await fetch(`${API_BASE}/api/scan-bill`, { method: "POST", body: formData });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || `Scan failed (${res.status})`);
    }
    const data = await res.json();
    renderBillScanResult(data, currentBillPreviewUrl);
  } catch (err) {
    billModalBody.innerHTML = `<p class="empty-state" style="color:#b91c1c;">${escapeHtml(err.message)}</p>`;
    billTotalLabel.textContent = "Scan failed";
  }
});

saveBillBtn.addEventListener("click", async () => {
  const selected = currentBillItems.filter((i) => i.selected && Number(i.amount) > 0);
  if (!selected.length) return;
  saveBillBtn.disabled = true;
  try {
    const res = await fetch(`${API_BASE}/api/transactions/batch`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        items: selected.map((i) => ({
          profile_id: activeProfileId,
          tx_type: i.tx_type,
          amount: Number(i.amount),
          category: i.category,
          crop: i.crop || (activeProfile ? activeProfile.default_entity : "General"),
          description: i.description || i.category,
          language: prefs.language,
          raw_input: "Scanned Bill",
        })),
      }),
    });
    if (!res.ok) throw new Error("Could not save scanned items.");
    const saved = await res.json();
    const total = saved.reduce((s, t) => s + Number(t.amount), 0);
    closeBillModalFn();
    appendBotBubble({
      reply_telugu: `బిల్ నుండి ${saved.length} అంశాలు (మొత్తం ${formatINR(total)}) సేవ్ చేశాను.`,
      reply_tenglish: `Saved ${saved.length} scanned items (${formatINR(total)}) to your ledger.`,
    });
    showToast(`Saved ${saved.length} bill items (${formatINR(total)})`);
    await refreshDashboard();
  } catch (err) {
    showToast(err.message, { type: "error" });
    saveBillBtn.disabled = false;
  }
});

// --- Edit & Delete (with Undo Toast!) ---
function openEditModal(tx) {
  document.getElementById("editId").value = tx.id;
  document.getElementById("editType").value = tx.tx_type;
  document.getElementById("editAmount").value = tx.amount;
  document.getElementById("editCrop").value = tx.crop;
  document.getElementById("editCategory").value = tx.category;
  document.getElementById("editDesc").value = tx.description || "";
  editModal.classList.remove("hidden");
}

function closeEditModalFn() {
  editModal.classList.add("hidden");
}

editForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = document.getElementById("editId").value;
  const payload = {
    tx_type: document.getElementById("editType").value,
    amount: parseFloat(document.getElementById("editAmount").value),
    crop: document.getElementById("editCrop").value.trim() || "General",
    category: document.getElementById("editCategory").value,
    description: document.getElementById("editDesc").value.trim(),
  };
  try {
    const res = await fetch(`${API_BASE}/api/transactions/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error("Update failed.");
    closeEditModalFn();
    showToast("Record updated!");
    await refreshDashboard();
  } catch (err) {
    showToast(err.message, { type: "error" });
  }
});

async function deleteTx(id, offerUndo = true) {
  const backup = lastTransactions.find((t) => t.id === id);
  try {
    await fetch(`${API_BASE}/api/transactions/${id}`, { method: "DELETE" });
    await refreshDashboard();
    if (offerUndo && backup) {
      showToast(`Deleted ${backup.crop} (${formatINR(backup.amount)})`, {
        actionLabel: "Undo",
        duration: 5500,
        onAction: async () => {
          await fetch(`${API_BASE}/api/transactions`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              profile_id: backup.profile_id || activeProfileId,
              tx_type: backup.tx_type,
              amount: backup.amount,
              category: backup.category,
              crop: backup.crop,
              description: backup.description,
              language: backup.language || prefs.language,
              raw_input: backup.raw_input || "",
            }),
          });
          await refreshDashboard();
        },
      });
    }
  } catch (_) {
    showToast("Could not delete record.", { type: "error" });
  }
}

// --- Charts (Chart.js) ---
function renderCharts(summary) {
  const expCanvas = document.getElementById("expenseChart");
  const expEmpty = document.getElementById("expenseEmpty");
  const cropCanvas = document.getElementById("cropChart");
  const cropEmpty = document.getElementById("cropEmpty");

  if (typeof Chart === "undefined") {
    expEmpty.textContent = "Charts unavailable offline.";
    expEmpty.classList.remove("hidden");
    cropEmpty.textContent = "Charts unavailable offline.";
    cropEmpty.classList.remove("hidden");
    return;
  }

  // Expense Donut Chart
  const catEntries = Object.entries(summary.expense_by_category || {});
  if (expenseChartInstance) expenseChartInstance.destroy();
  if (catEntries.length === 0) {
    expEmpty.classList.remove("hidden");
    expCanvas.classList.add("hidden");
  } else {
    expEmpty.classList.add("hidden");
    expCanvas.classList.remove("hidden");
    const totalExp = catEntries.reduce((a, [, v]) => a + v, 0);
    expenseChartInstance = new Chart(expCanvas, {
      type: "doughnut",
      data: {
        labels: catEntries.map(([k]) => k),
        datasets: [
          {
            data: catEntries.map(([, v]) => v),
            backgroundColor: ["#15803d", "#f59e0b", "#0d9488", "#2563eb", "#9333ea", "#ea580c", "#64748b"],
            borderWidth: 2,
            borderColor: "#ffffff",
            hoverOffset: 8,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "62%",
        plugins: {
          legend: { position: "bottom", labels: { boxWidth: 11, font: { family: "Plus Jakarta Sans", size: 11 } } },
          tooltip: {
            callbacks: {
              label: (ctx) => {
                const pct = totalExp > 0 ? Math.round((ctx.raw / totalExp) * 100) : 0;
                return ` ${ctx.label}: ${formatINR(ctx.raw)} (${pct}%)`;
              },
            },
          },
        },
      },
    });
  }

  // Sales vs Expenses Grouped Bar Chart
  const crops = summary.crop_breakdown || [];
  const isDark = document.body.dataset.theme === "dark";
  const tickColor = isDark ? "#b8c9be" : "#4b5d52";
  const gridColor = isDark ? "rgba(255,255,255,0.08)" : "rgba(15,63,36,0.08)";
  if (cropChartInstance) cropChartInstance.destroy();
  if (crops.length === 0) {
    cropEmpty.classList.remove("hidden");
    cropCanvas.classList.add("hidden");
  } else {
    cropEmpty.classList.add("hidden");
    cropCanvas.classList.remove("hidden");
    cropChartInstance = new Chart(cropCanvas, {
      type: "bar",
      data: {
        labels: crops.map((c) => c.crop),
        datasets: [
          {
            label: (activeProfile && activeProfile.income_label) || "Income",
            data: crops.map((c) => c.sales),
            backgroundColor: "#16a34a",
            borderRadius: 6,
          },
          {
            label: "Expenses",
            data: crops.map((c) => c.expenses),
            backgroundColor: "#f59e0b",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "bottom", labels: { color: tickColor, boxWidth: 11, font: { family: "Plus Jakarta Sans", size: 11 } } },
          tooltip: {
            callbacks: { label: (ctx) => ` ${ctx.dataset.label}: ${formatINR(ctx.raw)}` },
          },
        },
        scales: {
          x: { ticks: { color: tickColor }, grid: { display: false } },
          y: {
            beginAtZero: true,
            grid: { color: gridColor },
            ticks: { color: tickColor, callback: (v) => "₹" + Number(v).toLocaleString("en-IN") },
          },
        },
      },
    });
  }

  // Est. Net Profit / Loss Horizontal Bar Chart
  const profitCanvas = document.getElementById("profitChart");
  const profitEmpty = document.getElementById("profitEmpty");
  const marginBadge = document.getElementById("marginBadge");
  if (marginBadge) {
    if (summary.total_sales > 0) {
      const margin = Math.round((summary.net_profit / summary.total_sales) * 100);
      marginBadge.textContent = `Est. ${margin}%`;
    } else {
      marginBadge.textContent = "Est.";
    }
  }
  if (profitChartInstance) profitChartInstance.destroy();
  if (crops.length === 0) {
    profitEmpty.classList.remove("hidden");
    profitCanvas.classList.add("hidden");
  } else {
    profitEmpty.classList.add("hidden");
    profitCanvas.classList.remove("hidden");
    profitChartInstance = new Chart(profitCanvas, {
      type: "bar",
      data: {
        labels: crops.map((c) => c.crop),
        datasets: [
          {
            label: "Est. Net",
            data: crops.map((c) => c.net_profit),
            backgroundColor: crops.map((c) => (c.net_profit >= 0 ? "#16a34a" : "#dc2626")),
            borderRadius: 6,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: { label: (ctx) => ` Est. Net: ${formatINR(ctx.raw)}` },
          },
        },
        scales: {
          x: {
            grid: { color: gridColor },
            ticks: { color: tickColor, callback: (v) => "₹" + Number(v).toLocaleString("en-IN") },
          },
          y: { ticks: { color: tickColor }, grid: { display: false } },
        },
      },
    });
  }
}

// --- Data Loaders ---
async function loadSummary() {
  const res = await fetch(`${API_BASE}/api/summary?profile=${encodeURIComponent(activeProfileId)}`);
  const data = await res.json();
  latestSummary = data;

  animateNumber(document.getElementById("kpiSales"), data.total_sales);
  animateNumber(document.getElementById("kpiExpenses"), data.total_expenses);
  animateNumber(document.getElementById("kpiProfit"), data.net_profit);
  animateNumber(document.getElementById("kpiLosses"), data.total_losses);
  document.getElementById("expenseTotalBadge").textContent = formatINR(data.total_expenses);

  const printMeta = document.getElementById("printMeta");
  if (printMeta) {
    printMeta.textContent = `Generated ${new Date().toLocaleString("en-IN")} • Estimated net result excludes farmer-reported crop losses.`;
  }

  renderCharts(data);

  const cropEl = document.getElementById("cropBreakdown");
  if (!data.crop_breakdown || data.crop_breakdown.length === 0) {
    cropEl.innerHTML = `<p class="empty-state">No crop data yet. Log an expense or sale to compare crops.</p>`;
  } else {
    cropEl.innerHTML = data.crop_breakdown
      .map((c) => {
        const color = c.net_profit >= 0 ? "#15803d" : "#b91c1c";
        const lossChip = c.losses > 0
          ? `<span class="crop-loss-chip">Loss (sep): ${formatINR(c.losses)}</span>`
          : "";
        return `
          <div class="crop-item">
            <div class="crop-item-left">
              <strong>${escapeHtml(c.crop)}</strong>
              <div class="crop-meta tabular">
                <span>Sales: ${formatINR(c.sales)}</span>
                <span>• Exp: ${formatINR(c.expenses)}</span>
                ${lossChip}
              </div>
            </div>
            <div class="crop-net tabular">
              <strong style="color:${color}">${formatINR(c.net_profit)}</strong>
              <small>Est. Net</small>
            </div>
          </div>`;
      })
      .join("");
  }
}

async function loadInsights() {
  try {
    const res = await fetch(`${API_BASE}/api/insights?profile=${encodeURIComponent(activeProfileId)}`);
    const data = await res.json();
    const section = document.getElementById("insightsSection");
    const items = data.insights || [];
    section.innerHTML = items
      .map(
        (ins) => `
        <div class="insight-card ${escapeHtml(ins.type || "info")}">
          <div class="insight-title">${escapeHtml(ins.title)}</div>
          <p class="insight-en">${escapeHtml(ins.text_en)}</p>
          <p class="insight-te telugu">${escapeHtml(ins.text_te)}</p>
        </div>`
      )
      .join("");
  } catch (_) {
    // Non-critical
  }
}

async function loadTransactions() {
  const params = new URLSearchParams();
  params.set("profile", activeProfileId);
  if (currentFilter) params.set("tx_type", currentFilter);
  if (currentSearch.trim()) params.set("search", currentSearch.trim());
  if (currentDays) params.set("days", currentDays);
  if (currentSort) params.set("sort", currentSort);
  const res = await fetch(`${API_BASE}/api/transactions?${params.toString()}`);
  const items = await res.json();
  lastTransactions = items;

  document.getElementById("txCountBadge").textContent = String(items.length);

  const lossCount = items.filter((t) => t.tx_type === "loss").length;
  if (!currentFilter && !currentSearch) {
    document.getElementById("kpiLossCount").textContent =
      lossCount > 0 ? `${lossCount} farmer-reported • excluded from net` : "Farmer-reported • excluded from net";
  }

  const tbody = document.getElementById("txTableBody");
  if (!items.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="empty-state">No matching records. Tap the mic, scan a bill, or click <strong>Demo</strong>.</td></tr>`;
    return;
  }

  tbody.innerHTML = items
    .map(
      (tx) => `
      <tr>
        <td><span class="badge ${escapeHtml(tx.tx_type)}">${escapeHtml(tx.tx_type)}</span></td>
        <td><strong>${escapeHtml(tx.crop)}</strong></td>
        <td>${escapeHtml(tx.category)}</td>
        <td>${escapeHtml(tx.description || "-")}</td>
        <td class="right tabular"><strong>${formatINR(tx.amount)}</strong></td>
        <td class="right no-print">
          <div class="row-actions">
            <button class="action-btn" data-edit="${tx.id}" type="button">Edit</button>
            <button class="action-btn del" data-del="${tx.id}" type="button">Delete</button>
          </div>
        </td>
      </tr>`
    )
    .join("");

  tbody.querySelectorAll("[data-edit]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tx = lastTransactions.find((t) => t.id === Number(btn.dataset.edit));
      if (tx) openEditModal(tx);
    });
  });

  tbody.querySelectorAll("[data-del]").forEach((btn) => {
    btn.addEventListener("click", () => deleteTx(Number(btn.dataset.del), true));
  });
}

async function loadBudget() {
  try {
    const res = await fetch(`${API_BASE}/api/budgets?profile=${encodeURIComponent(activeProfileId)}`);
    const b = await res.json();
    const card = document.getElementById("budgetSection");
    const badge = document.getElementById("budgetStatusBadge");
    const sumText = document.getElementById("budgetSummaryText");
    const alertTe = document.getElementById("budgetAlertTe");
    const fill = document.getElementById("budgetFill");
    const spentLbl = document.getElementById("budgetSpentLabel");
    const pctLbl = document.getElementById("budgetPercentLabel");
    const remLbl = document.getElementById("budgetRemainLabel");

    card.classList.remove("warning", "exceeded");
    badge.className = `budget-badge ${b.status}`;
    spentLbl.textContent = `Spent: ${formatINR(b.spent_amount)}`;
    budgetInput.value = b.limit_amount > 0 ? String(Math.round(b.limit_amount)) : "";

    if (b.status === "none") {
      badge.textContent = "No Limit Set";
      fill.style.width = "0%";
      pctLbl.textContent = "0% used";
      remLbl.textContent = "Remaining: —";
      sumText.textContent = "Set a spending cap to track live progress and get overspend alerts.";
      alertTe.classList.add("hidden");
    } else if (b.status === "exceeded") {
      card.classList.add("exceeded");
      badge.textContent = "Over Budget";
      fill.style.width = "100%";
      pctLbl.textContent = `${b.percent_used}% used`;
      remLbl.textContent = `Over by ${formatINR(Math.abs(b.remaining_amount))}`;
      sumText.textContent = `Spending passed your ${formatINR(b.limit_amount)} limit by ${formatINR(Math.abs(b.remaining_amount))}!`;
      alertTe.textContent = `హెచ్చరిక: మీ బడ్జెట్ పరిమితి (${formatINR(b.limit_amount)}) దాటిపోయింది!`;
      alertTe.classList.remove("hidden");
    } else if (b.status === "warning") {
      card.classList.add("warning");
      badge.textContent = "Near Limit";
      fill.style.width = `${Math.min(100, b.percent_used)}%`;
      pctLbl.textContent = `${b.percent_used}% used`;
      remLbl.textContent = `Left: ${formatINR(b.remaining_amount)}`;
      sumText.textContent = `You have used ${b.percent_used}% of your ${formatINR(b.limit_amount)} budget.`;
      alertTe.textContent = `జాగ్రత్త: మీ బడ్జెట్‌లో ${Math.round(b.percent_used)}% ఖర్చు అయింది.`;
      alertTe.classList.remove("hidden");
    } else {
      badge.textContent = "On Track";
      fill.style.width = `${Math.min(100, b.percent_used)}%`;
      pctLbl.textContent = `${b.percent_used}% used`;
      remLbl.textContent = `Left: ${formatINR(b.remaining_amount)}`;
      sumText.textContent = `Healthy pace — ${formatINR(b.remaining_amount)} remaining under your ${formatINR(b.limit_amount)} cap.`;
      alertTe.classList.add("hidden");
    }
  } catch (_) {
    // Non-critical
  }
}

async function refreshDashboard() {
  await Promise.all([loadSummary(), loadTransactions(), loadInsights(), loadStock(), loadBudget()]);
}

function renderQuickChips() {
  const chipMap = (activeProfile && activeProfile.quick_chips) || CHIP_SETS;
  const chips = chipMap[prefs.language] || chipMap.tenglish || CHIP_SETS.tenglish;
  quickChips.innerHTML = chips
    .map((c) => `<button class="chip" type="button" data-text="${escapeHtml(c.text)}">${escapeHtml(c.label)}</button>`)
    .join("");
  quickChips.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      sendToAssistant(chip.getAttribute("data-text"), { sourceLabel: "Quick Prompt" });
    });
  });
}

// --- Load Recent Chat History on Startup ---
async function loadChatHistory() {
  try {
    const welcomeTe = (activeProfile && activeProfile.welcome_te) || "నమస్కారం! మీ ఖర్చులు, ఆదాయం లేదా నష్టాలను చెప్పండి.";
    const welcomeTen = (activeProfile && activeProfile.welcome_ten) || "Namaskaram! Tell me an expense, income, or loss.";
    chatFeed.innerHTML = `
      <div class="chat-msg bot welcome-msg">
        <div class="msg-avatar">${activeProfile && activeProfile.icon ? escapeHtml(activeProfile.icon) : "RM"}</div>
        <div class="msg-body">
          <p class="msg-te telugu">${escapeHtml(welcomeTe)}</p>
          <p class="msg-ten">${escapeHtml(welcomeTen)}</p>
        </div>
      </div>`;
    const res = await fetch(`${API_BASE}/api/chat-history?profile=${encodeURIComponent(activeProfileId)}&limit=6`);
    const logs = await res.json();
    if (!logs.length) return;
    logs.forEach((log) => {
      appendUserBubble(log.user_message, "Previous");
      const wrap = document.createElement("div");
      wrap.className = "chat-msg bot";
      wrap.innerHTML = `
        <div class="msg-avatar">AI</div>
        <div class="msg-body">
          <p class="${log.language === "telugu" ? "msg-te telugu" : "msg-ten"}">${escapeHtml(log.assistant_reply)}</p>
        </div>`;
      chatFeed.appendChild(wrap);
    });
    scrollChatToBottom();
  } catch (_) {
    // Silent
  }
}

// --- Stock / Materials Inventory Tracker ---
async function loadStock() {
  const showByDefault = activeProfile ? Boolean(activeProfile.show_stock) : false;
  try {
    const res = await fetch(`${API_BASE}/api/stock?profile=${encodeURIComponent(activeProfileId)}`);
    const items = await res.json();
    if (!showByDefault && items.length === 0) {
      stockSection.classList.add("hidden");
      return;
    }
    stockSection.classList.remove("hidden");
    if (!items.length) {
      stockGrid.innerHTML = `<p class="empty-state">No stock items yet. Say "50 bags cement 18000" or click <strong>+ Add Item</strong>.</p>`;
      return;
    }
    stockGrid.innerHTML = items
      .map((s) => {
        const pct = s.quantity_in > 0 ? Math.min(100, Math.round((s.remaining / s.quantity_in) * 100)) : 0;
        const stepIn = s.unit === "pcs" || s.unit === "bricks" ? 500 : s.unit === "kg" ? 50 : 10;
        const stepUsed = s.unit === "pcs" || s.unit === "bricks" ? 200 : s.unit === "kg" ? 25 : 5;
        return `
          <div class="stock-item ${s.is_low ? "low" : ""}">
            <div class="stock-item-head">
              <div>
                <div class="stock-item-name">${escapeHtml(s.item_name)}</div>
                <div class="stock-site">${escapeHtml(s.site_or_group)}</div>
              </div>
              ${s.is_low ? `<span class="low-badge">Low Stock</span>` : ""}
            </div>
            <div class="stock-numbers tabular">
              <span><strong>${s.remaining}</strong> ${escapeHtml(s.unit)} left</span>
              <span>In: ${s.quantity_in} • Used: ${s.quantity_used}</span>
            </div>
            <div class="stock-track"><div class="stock-fill" style="width:${pct}%"></div></div>
            <div class="stock-actions no-print">
              <button class="mini-btn" data-stock-adj="${s.id}" data-action="in" data-amt="${stepIn}" type="button">+${stepIn} In</button>
              <button class="mini-btn" data-stock-adj="${s.id}" data-action="used" data-amt="${stepUsed}" type="button">−${stepUsed} Used</button>
              <button class="mini-btn danger" data-stock-del="${s.id}" type="button">Remove</button>
            </div>
          </div>`;
      })
      .join("");

    stockGrid.querySelectorAll("[data-stock-adj]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.stockAdj;
        await fetch(`${API_BASE}/api/stock/${id}/adjust`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: btn.dataset.action, amount: parseFloat(btn.dataset.amt) }),
        });
        await Promise.all([loadStock(), loadInsights()]);
      });
    });

    stockGrid.querySelectorAll("[data-stock-del]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await fetch(`${API_BASE}/api/stock/${btn.dataset.stockDel}`, { method: "DELETE" });
        await Promise.all([loadStock(), loadInsights()]);
      });
    });
  } catch (_) {
    // Non-critical
  }
}

toggleAddStockBtn.addEventListener("click", () => {
  addStockForm.classList.toggle("hidden");
});

addStockForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    profile_id: activeProfileId,
    item_name: document.getElementById("stockItemName").value.trim(),
    site_or_group: document.getElementById("stockSite").value.trim() || (activeProfile ? activeProfile.default_entity : "General"),
    unit: document.getElementById("stockUnit").value.trim() || "bags",
    quantity_in: parseFloat(document.getElementById("stockQtyIn").value) || 0,
    quantity_used: 0,
    low_threshold: parseFloat(document.getElementById("stockLowThreshold").value) || 10,
  };
  await fetch(`${API_BASE}/api/stock`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  addStockForm.reset();
  document.getElementById("stockUnit").value = "bags";
  document.getElementById("stockLowThreshold").value = "10";
  addStockForm.classList.add("hidden");
  showToast(`Added ${payload.item_name} to stock!`);
  await Promise.all([loadStock(), loadInsights()]);
});

// --- Multi-Profession Mode Switcher ---
function renderModeTabs() {
  if (!allProfiles.length) return;
  modeTabs.innerHTML = allProfiles
    .map(
      (p) => `<button class="mode-tab ${p.id === activeProfileId ? "active" : ""}" data-profile="${escapeHtml(p.id)}" type="button">${escapeHtml(p.icon || "✨")} ${escapeHtml(p.short_label)}</button>`
    )
    .join("");
  modeTabs.querySelectorAll(".mode-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchProfile(btn.dataset.profile));
  });
}

function populateCategorySelects(categories) {
  const html = categories.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
  document.getElementById("txCategory").innerHTML = html;
  document.getElementById("editCategory").innerHTML = html;
}

function applyProfileToUI(profile) {
  if (!profile) return;
  activeProfile = profile;
  activeProfileId = profile.id;
  localStorage.setItem("rm_profile", activeProfileId);

  document.body.dataset.accent = profile.accent || "green";
  document.getElementById("brandName").textContent = profile.brand_name;
  document.getElementById("brandSubtitle").textContent = profile.subtitle_te;
  document.getElementById("printTitle").textContent = `${profile.brand_name} — Financial Passbook (ఖాతా పుస్తకం)`;
  document.getElementById("exportCsvLink").setAttribute("href", `${API_BASE}/api/export/csv?profile=${encodeURIComponent(profile.id)}`);

  chatInput.placeholder = profile.placeholder;
  document.getElementById("billModalTitle").textContent = profile.bill_title || "AI Bill Scanner";
  document.getElementById("stockTitle").textContent = profile.stock_title || "Material Stock";
  document.getElementById("stockSubtitle").textContent = profile.stock_subtitle || "Track quantities";

  document.getElementById("kpiSalesLabel").textContent = profile.income_label;
  document.getElementById("kpiSalesTe").textContent = `(${profile.income_label_te})`;
  document.getElementById("kpiSalesSub").textContent = profile.income_sub;

  document.getElementById("kpiExpensesLabel").textContent = profile.expense_label;
  document.getElementById("kpiExpensesTe").textContent = `(${profile.expense_label_te})`;
  document.getElementById("kpiExpensesSub").textContent = profile.expense_sub;

  document.getElementById("kpiProfitLabel").textContent = profile.net_label;
  document.getElementById("kpiLossesLabel").textContent = profile.loss_label;
  document.getElementById("kpiLossesTe").textContent = `(${profile.loss_label_te})`;
  document.getElementById("kpiLossCount").textContent = profile.loss_sub;

  document.getElementById("txEntityLabel").textContent = profile.entity_label;
  document.getElementById("txCrop").placeholder = profile.entity_placeholder;
  document.getElementById("txCrop").value = profile.default_entity;
  document.getElementById("entitySummaryTitle").textContent = `${profile.entity_label}-Wise Summary`;
  document.getElementById("profitChartTitle").textContent = `${profile.entity_label} Net Profit`;
  document.getElementById("ledgerEntityCol").textContent = profile.entity_label;

  populateCategorySelects(profile.categories || ["General"]);
  renderQuickChips();
  renderModeTabs();

  if (profile.weather_mode === "compact") {
    weatherCard.classList.add("hidden");
  } else {
    weatherCard.classList.remove("hidden");
  }
}

async function switchProfile(profileId) {
  const target = allProfiles.find((p) => p.id === profileId) || allProfiles[0];
  if (!target) return;
  currentFilter = "";
  currentSearch = "";
  searchInput.value = "";
  document.querySelectorAll(".filter-btn").forEach((b) => b.classList.toggle("active", b.dataset.filter === ""));
  applyProfileToUI(target);
  await Promise.all([
    refreshDashboard(),
    loadChatHistory(),
    target.weather_mode !== "compact" ? loadWeather() : Promise.resolve(),
  ]);
  showToast(`Switched to ${target.icon} ${target.brand_name}`);
}

async function loadProfiles() {
  try {
    const res = await fetch(`${API_BASE}/api/profiles`);
    const data = await res.json();
    allProfiles = data.profiles || [];
    const initial = allProfiles.find((p) => p.id === activeProfileId) || allProfiles[0];
    if (initial) applyProfileToUI(initial);
  } catch (_) {
    // Fallback
  }
}

addCustomModeBtn.addEventListener("click", () => customModeModal.classList.remove("hidden"));
closeCustomModeModal.addEventListener("click", () => customModeModal.classList.add("hidden"));
cancelCustomModeBtn.addEventListener("click", () => customModeModal.classList.add("hidden"));

addCustomModeBtn.addEventListener("click", () => {
  setCmVoiceState("ready");
  customModeModal.classList.remove("hidden");
});
closeCustomModeModal.addEventListener("click", () => customModeModal.classList.add("hidden"));
cancelCustomModeBtn.addEventListener("click", () => customModeModal.classList.add("hidden"));

// --- AI Voice & Text Auto-Fill for Custom Business Form ---
let cmRecorder = null;
let cmStream = null;
let cmChunks = [];
let cmRecording = false;

function setCmVoiceState(state, statusText = "") {
  cmVoiceFillBtn.classList.remove("listening", "thinking");
  if (state === "listening") {
    cmVoiceFillBtn.classList.add("listening");
    cmVoiceFillLabel.textContent = "Tap to Stop";
    cmVoiceStatus.textContent = statusText || "Listening... describe your business!";
  } else if (state === "thinking") {
    cmVoiceFillBtn.classList.add("thinking");
    cmVoiceFillLabel.textContent = "Filling Form...";
    cmVoiceStatus.textContent = statusText || "AI is filling the fields...";
  } else {
    cmVoiceFillLabel.textContent = "Speak to Fill Form";
    cmVoiceStatus.textContent = statusText || 'e.g. "I run a dairy farm tracking sheds, feed, medicine, milk sales"';
  }
}

function applyAiFieldsToCustomForm(fields, transcript = "") {
  const mapping = [
    ["cmBrandName", fields.brand_name],
    ["cmEntityLabel", fields.entity_label],
    ["cmIncomeLabel", fields.income_label],
    ["cmLossLabel", fields.loss_label],
    ["cmCategories", fields.categories],
  ];
  mapping.forEach(([id, val]) => {
    const el = document.getElementById(id);
    if (!el || !val) return;
    el.value = val;
    el.classList.add("ai-filled");
    setTimeout(() => el.classList.remove("ai-filled"), 1600);
  });
  if (transcript) cmPromptInput.value = transcript;
  const msg = prefs.language === "telugu" ? fields.reply_telugu : fields.reply_tenglish;
  setCmVoiceState("ready", msg || "Form filled! Review and click Create & Switch.");
  fetchAndPlayTTS({ reply_telugu: fields.reply_telugu, reply_tenglish: fields.reply_tenglish, reply_text: msg });
}

async function fillCustomFormFromText(text) {
  const clean = (text || "").trim();
  if (!clean) {
    showToast("Type or speak your business description first.", { type: "error" });
    return;
  }
  unlockAudioPlayback();
  setCmVoiceState("thinking", "Gemini is filling the form...");
  try {
    const res = await fetch(`${API_BASE}/api/profiles/custom/parse-text`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: clean, language: prefs.language }),
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || "Could not fill form.");
    }
    const data = await res.json();
    applyAiFieldsToCustomForm(data.fields, data.transcript);
  } catch (err) {
    setCmVoiceState("ready", err.message);
    showToast(err.message, { type: "error" });
  }
}

cmTextFillBtn.addEventListener("click", () => fillCustomFormFromText(cmPromptInput.value));

cmVoiceFillBtn.addEventListener("click", async () => {
  unlockAudioPlayback();
  stopSpeaking();

  if (cmRecording) {
    cmRecording = false;
    if (cmRecorder && cmRecorder.state !== "inactive") cmRecorder.stop();
    return;
  }

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === "undefined") {
    if (!SpeechRecognition) {
      showToast("Mic unavailable — type your business description and click Auto-Fill.", { type: "error" });
      return;
    }
    const rec = new SpeechRecognition();
    rec.lang = prefs.language === "telugu" ? "te-IN" : "en-IN";
    rec.onstart = () => setCmVoiceState("listening", "Listening (browser mic)...");
    rec.onresult = (ev) => fillCustomFormFromText(ev.results[0][0].transcript);
    rec.onerror = () => setCmVoiceState("ready", "Mic error — try typing below.");
    rec.start();
    return;
  }

  try {
    cmStream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : MediaRecorder.isTypeSupported("audio/webm")
      ? "audio/webm"
      : "";
    cmChunks = [];
    cmRecorder = new MediaRecorder(
      cmStream,
      mimeType ? { mimeType, audioBitsPerSecond: 32000 } : { audioBitsPerSecond: 32000 }
    );
    cmRecorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) cmChunks.push(e.data);
    };
    cmRecorder.onstop = async () => {
      const blob = new Blob(cmChunks, { type: cmRecorder.mimeType || "audio/webm" });
      if (cmStream) {
        cmStream.getTracks().forEach((t) => t.stop());
        cmStream = null;
      }
      if (blob.size < 400) {
        setCmVoiceState("ready", "Too short — tap and speak again.");
        return;
      }
      setCmVoiceState("thinking", "Transcribing & filling form...");
      try {
        const fd = new FormData();
        fd.append("audio", blob, `custom_mode.${audioExtensionForBlob(blob)}`);
        fd.append("language", prefs.language);
        const res = await fetch(`${API_BASE}/api/profiles/custom/parse-voice`, { method: "POST", body: fd });
        if (!res.ok) {
          const errData = await res.json().catch(() => ({}));
          throw new Error(errData.detail || "Could not process voice.");
        }
        const data = await res.json();
        applyAiFieldsToCustomForm(data.fields, data.transcript);
      } catch (err) {
        setCmVoiceState("ready", err.message);
        showToast(err.message, { type: "error" });
      }
    };
    cmRecording = true;
    cmRecorder.start();
    setCmVoiceState("listening");
  } catch (_) {
    setCmVoiceState("ready", "Mic denied — type below & click Auto-Fill.");
  }
});

customModeForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    brand_name: document.getElementById("cmBrandName").value.trim(),
    entity_label: document.getElementById("cmEntityLabel").value.trim(),
    income_label: document.getElementById("cmIncomeLabel").value.trim(),
    loss_label: document.getElementById("cmLossLabel").value.trim(),
    categories: document.getElementById("cmCategories").value.trim(),
  };
  try {
    const res = await fetch(`${API_BASE}/api/profiles/custom`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error("Could not create mode.");
    const created = await res.json();
    customModeModal.classList.add("hidden");
    customModeForm.reset();
    await loadProfiles();
    await switchProfile(created.id);
  } catch (err) {
    showToast(err.message, { type: "error" });
  }
});

// --- WhatsApp Share Summary ---
shareBtn.addEventListener("click", async () => {
  if (!latestSummary) await loadSummary();
  const s = latestSummary || {};
  const p = activeProfile || {};
  const text = [
    `${p.icon || "🌾"} *${p.brand_name || "RythuMitra AI"} — Summary*`,
    `• ${p.income_label || "Sales"}: ${formatINR(s.total_sales)}`,
    `• ${p.expense_label || "Expenses"}: ${formatINR(s.total_expenses)}`,
    `• ${p.net_label || "Est. Net Result"}: ${formatINR(s.net_profit)} _(estimate only)_`,
    `• ${p.loss_label || "Losses"} (separate): ${formatINR(s.total_losses)}`,
    "",
    `మొత్తం ${p.income_label_te || "అమ్మకాలు"}: ${formatINR(s.total_sales)} | ఖర్చులు: ${formatINR(s.total_expenses)}`,
    `అంచనా నికర ఆదాయం: ${formatINR(s.net_profit)} (${p.loss_label_te || "నష్టం"} విడిగా)`,
  ].join("\n");

  try {
    await navigator.clipboard.writeText(text);
    showToast("WhatsApp summary copied! Paste it into any chat.");
  } catch (_) {
    window.prompt("Copy this summary:", text);
  }
});

printBtn.addEventListener("click", () => window.print());

// --- Settings Sync ---
function applyPrefsToUI() {
  langSelect.value = prefs.language;
  voiceSelect.value = prefs.voice;
  speedSlider.value = String(prefs.speed);
  speedLabel.textContent = `${prefs.speed.toFixed(2).replace(/\.?0+$/, "")}x`;
  autoSpeakToggle.checked = prefs.autoSpeak;
  speakTeluguToggle.checked = prefs.speakTelugu;
  renderQuickChips();
}

langSelect.addEventListener("change", () => {
  prefs.language = langSelect.value;
  localStorage.setItem("rm_lang", prefs.language);
  renderQuickChips();
});

voiceSettingsBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  const isHidden = voicePopover.classList.toggle("hidden");
  voiceSettingsBtn.setAttribute("aria-expanded", String(!isHidden));
});

document.addEventListener("click", (e) => {
  if (!voicePopover.contains(e.target) && !voiceSettingsBtn.contains(e.target)) {
    voicePopover.classList.add("hidden");
    voiceSettingsBtn.setAttribute("aria-expanded", "false");
  }
});

voiceSelect.addEventListener("change", () => {
  prefs.voice = voiceSelect.value;
  localStorage.setItem("rm_voice", prefs.voice);
});

speedSlider.addEventListener("input", () => {
  prefs.speed = parseFloat(speedSlider.value);
  speedLabel.textContent = `${prefs.speed.toFixed(2).replace(/\.?0+$/, "")}x`;
  localStorage.setItem("rm_speed", String(prefs.speed));
});

autoSpeakToggle.addEventListener("change", () => {
  prefs.autoSpeak = autoSpeakToggle.checked;
  localStorage.setItem("rm_autospeak", String(prefs.autoSpeak));
});

speakTeluguToggle.addEventListener("change", () => {
  prefs.speakTelugu = speakTeluguToggle.checked;
  localStorage.setItem("rm_speakte", String(prefs.speakTelugu));
});

// --- Events ---
micBtn.addEventListener("click", toggleMicRecording);
mobileMicBtn.addEventListener("click", toggleMicRecording);
stopAudioBtn.addEventListener("click", stopSpeaking);

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = chatInput.value.trim();
  if (!text) return;
  chatInput.value = "";
  sendToAssistant(text, { sourceLabel: "Typed" });
});

clearChatBtn.addEventListener("click", async () => {
  await fetch(`${API_BASE}/api/chat-history/clear?profile=${encodeURIComponent(activeProfileId)}`, { method: "POST" });
  const wTe = (activeProfile && activeProfile.welcome_te) || "నమస్కారం! కొత్త సంభాషణ ప్రారంభించబడింది.";
  const wTen = (activeProfile && activeProfile.welcome_ten) || "Namaskaram! Fresh conversation started.";
  chatFeed.innerHTML = `
    <div class="chat-msg bot welcome-msg">
      <div class="msg-avatar">${activeProfile && activeProfile.icon ? escapeHtml(activeProfile.icon) : "RM"}</div>
      <div class="msg-body">
        <p class="msg-te telugu">${escapeHtml(wTe)}</p>
        <p class="msg-ten">${escapeHtml(wTen)}</p>
      </div>
    </div>`;
  showToast("Chat history cleared");
});

manualForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const defaultEntity = (activeProfile && activeProfile.default_entity) || "General";
  const payload = {
    profile_id: activeProfileId,
    tx_type: document.getElementById("txType").value,
    amount: parseFloat(document.getElementById("txAmount").value),
    crop: document.getElementById("txCrop").value.trim() || defaultEntity,
    category: document.getElementById("txCategory").value,
    description: document.getElementById("txDesc").value.trim(),
    language: prefs.language,
  };
  await fetch(`${API_BASE}/api/transactions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  manualForm.reset();
  document.getElementById("txCrop").value = defaultEntity;
  calcPreview.textContent = "= ₹0";
  showToast(`Saved ${payload.tx_type}: ${formatINR(payload.amount)} (${payload.crop})`);
  await refreshDashboard();
});

// --- Qty x Price Quick Calculator ---
function updateQtyCalc() {
  const q = parseFloat(calcQty.value) || 0;
  const p = parseFloat(calcPrice.value) || 0;
  const total = Math.round(q * p * 100) / 100;
  calcPreview.textContent = `= ${formatINR(total)}`;
  if (total > 0) {
    document.getElementById("txAmount").value = String(total);
    const unit = calcUnit.value.trim() || "units";
    document.getElementById("txDesc").value = `${q} ${unit} @ ₹${p.toLocaleString("en-IN")}`;
  }
}

toggleQtyHelperBtn.addEventListener("click", () => {
  qtyHelperRow.classList.toggle("hidden");
});
[calcQty, calcPrice, calcUnit].forEach((el) => el.addEventListener("input", updateQtyCalc));

// --- Budget Limit Form ---
budgetForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const limitVal = parseFloat(budgetInput.value);
  if (Number.isNaN(limitVal) || limitVal < 0) return;
  await fetch(`${API_BASE}/api/budgets`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ profile_id: activeProfileId, limit_amount: limitVal }),
  });
  showToast(limitVal > 0 ? `Budget limit set to ${formatINR(limitVal)}` : "Budget limit cleared");
  await loadBudget();
});

// --- Reset Current Mode ---
resetModeBtn.addEventListener("click", async () => {
  const label = (activeProfile && activeProfile.brand_name) || activeProfileId;
  if (!window.confirm(`Clear all transactions, stock, and chat history ONLY in ${label}? Other modes will stay untouched.`)) {
    return;
  }
  await fetch(`${API_BASE}/api/workspace/reset?profile=${encodeURIComponent(activeProfileId)}`, { method: "POST" });
  showToast(`Cleared ${label} workspace`);
  await Promise.all([refreshDashboard(), loadChatHistory()]);
});

// --- Dark / Light Mode Toggle ---
function applyTheme(theme) {
  document.body.dataset.theme = theme;
  themeIcon.textContent = theme === "dark" ? "☀️" : "🌙";
  localStorage.setItem("rm_theme", theme);
  if (latestSummary) renderCharts(latestSummary);
}
applyTheme(localStorage.getItem("rm_theme") || "light");

themeToggleBtn.addEventListener("click", () => {
  applyTheme(document.body.dataset.theme === "dark" ? "light" : "dark");
});

// --- Date Filter & Sort ---
dateFilterSelect.addEventListener("change", () => {
  currentDays = dateFilterSelect.value;
  loadTransactions();
});
sortSelect.addEventListener("change", () => {
  currentSort = sortSelect.value;
  loadTransactions();
});

seedBtn.addEventListener("click", async () => {
  const res = await fetch(`${API_BASE}/api/seed-demo?profile=${encodeURIComponent(activeProfileId)}`, { method: "POST" });
  const data = await res.json();
  showToast(data.message || "Demo data loaded!");
  await refreshDashboard();
});

document.querySelectorAll(".filter-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    currentFilter = btn.getAttribute("data-filter");
    loadTransactions();
  });
});

searchInput.addEventListener("input", () => {
  clearTimeout(searchDebounceTimer);
  searchDebounceTimer = setTimeout(() => {
    currentSearch = searchInput.value;
    loadTransactions();
  }, 180);
});

closeBillModal.addEventListener("click", closeBillModalFn);
cancelBillBtn.addEventListener("click", closeBillModalFn);
closeEditModal.addEventListener("click", closeEditModalFn);
cancelEditBtn.addEventListener("click", closeEditModalFn);

// Close modals with Escape
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    chatInput.focus();
    chatInput.select();
    return;
  }
  if (e.key === "Escape") {
    closeBillModalFn();
    closeEditModalFn();
    customModeModal.classList.add("hidden");
    voicePopover.classList.add("hidden");
  }
});

// --- Live Weather & Crop Growing Suitability ---
const WEATHER_SVGS = {
  sun: `<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#d97706" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4" fill="#fde047"/><path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>`,
  partly: `<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#0284c7" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2v2M4.93 4.93l1.41 1.41M20 12h2M17.66 6.34l1.41-1.41" stroke="#f59e0b"/><path d="M16 12a4 4 0 0 0-7.5-1.9" stroke="#f59e0b"/><path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z" fill="#e0f2fe"/></svg>`,
  cloud: `<svg width="34" height="34" viewBox="0 0 24 24" fill="#e2e8f0" stroke="#475569" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/></svg>`,
  fog: `<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#64748b" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.5 15H9a5 5 0 1 1 4.9-6h1.6a3.5 3.5 0 0 1 2 6Z" fill="#f1f5f9"/><path d="M4 18h16M6 21h12"/></svg>`,
  rain: `<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#0369a1" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.5 15H9a5 5 0 1 1 4.9-6h1.6a3.5 3.5 0 0 1 2 6Z" fill="#bae6fd"/><path d="M8 18v3m4-2v3m4-4v3"/></svg>`,
  storm: `<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#b91c1c" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.5 15H9a5 5 0 1 1 4.9-6h1.6a3.5 3.5 0 0 1 2 6Z" fill="#fee2e2" stroke="#475569"/><path d="m13 13-2 4h3l-2 4" stroke="#d97706"/></svg>`,
};

function statusLabel(status) {
  if (status === "best") return "Good";
  if (status === "caution") return "Caution";
  return "Wait";
}

function renderWeather(data) {
  latestWeather = data;
  const cur = data.current || {};
  const suit = data.suitability || {};
  const loc = data.location || {};

  document.getElementById("weatherIconBox").innerHTML = WEATHER_SVGS[cur.icon] || WEATHER_SVGS.partly;
  document.getElementById("weatherTemp").textContent = `${Math.round(cur.temp_c || 0)}°C`;
  document.getElementById("weatherCondEn").textContent = cur.condition_en || "Live Weather";
  document.getElementById("weatherCondTe").textContent = cur.condition_te || "";
  document.getElementById("weatherHumidity").textContent = `Humidity: ${cur.humidity ?? 0}%`;
  document.getElementById("weatherWind").textContent = `Wind: ${cur.wind_kmh ?? 0} km/h`;
  document.getElementById("weatherRain").textContent = `Rain: ${cur.rain_prob_today ?? 0}%`;
  document.getElementById("weatherLocName").textContent = loc.name || "Hyderabad, Telangana";

  const box = document.getElementById("weatherVerdictBox");
  box.className = `verdict-box ${escapeHtml(suit.verdict || "best")}`;
  document.getElementById("weatherVerdictBadge").textContent =
    suit.badge_en ? `${suit.badge_en} • ${suit.badge_te || ""}` : "Weather Checked";
  document.getElementById("weatherVerdictEn").textContent = suit.summary_en || "";
  document.getElementById("weatherVerdictTe").textContent = suit.summary_te || "";
  document.getElementById("weatherScore").textContent = String(suit.score ?? "--");
  document.getElementById("weatherScoreFill").style.width = `${Math.min(100, Math.max(0, suit.score || 0))}%`;

  const actEl = document.getElementById("weatherActivities");
  actEl.innerHTML = (suit.activities || [])
    .map(
      (a) => `
      <div class="activity-pill ${escapeHtml(a.status)}">
        <div class="activity-pill-head">
          <span>${escapeHtml(a.label_en)} <span class="telugu-inline">(${escapeHtml(a.label_te)})</span></span>
          <span class="act-dot">${statusLabel(a.status)}</span>
        </div>
        <span class="activity-note">${escapeHtml(prefs.language === "telugu" ? a.note_te : a.note_en)}</span>
      </div>`
    )
    .join("");

  const alertsEl = document.getElementById("weatherAlerts");
  const alerts = suit.alerts || [];
  if (!alerts.length) {
    alertsEl.classList.add("hidden");
    alertsEl.innerHTML = "";
  } else {
    alertsEl.classList.remove("hidden");
    alertsEl.innerHTML = alerts
      .map(
        (al) => `
        <div class="weather-alert ${escapeHtml(al.level)}">
          ${escapeHtml(prefs.language === "telugu" ? al.te : al.en)}
        </div>`
      )
      .join("");
  }

  document.getElementById("weatherCropTags").innerHTML = (suit.crop_tips || [])
    .map(
      (c) => `<span class="crop-tag ${escapeHtml(c.status)}">${escapeHtml(prefs.language === "telugu" ? c.crop_te : c.crop)}: ${statusLabel(c.status)}</span>`
    )
    .join("");

  document.getElementById("weatherForecast").innerHTML = (data.forecast || [])
    .map(
      (d) => `
      <div class="fc-day ${escapeHtml(d.verdict)}">
        <strong>${escapeHtml(d.label)}</strong>
        <div class="fc-temps tabular">${d.temp_max}° / ${d.temp_min}°</div>
        <div class="fc-rain tabular">${d.rain_prob}% rain</div>
      </div>`
    )
    .join("");
}

async function loadWeather({ city = null, lat = null, lon = null, save = false } = {}) {
  try {
    const params = new URLSearchParams();
    params.set("profile", activeProfileId);
    if (city) {
      params.set("city", city);
    } else if (lat !== null && lon !== null) {
      params.set("lat", String(lat));
      params.set("lon", String(lon));
    } else {
      const savedCity = localStorage.getItem("rm_weather_city");
      const savedLat = localStorage.getItem("rm_weather_lat");
      const savedLon = localStorage.getItem("rm_weather_lon");
      if (savedCity) params.set("city", savedCity);
      else if (savedLat && savedLon) {
        params.set("lat", savedLat);
        params.set("lon", savedLon);
      }
    }

    const qs = params.toString();
    const res = await fetch(`${API_BASE}/api/weather${qs ? "?" + qs : ""}`);
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || "Weather unavailable");
    }
    const data = await res.json();
    renderWeather(data);

    if (save && city) {
      localStorage.setItem("rm_weather_city", city);
      localStorage.removeItem("rm_weather_lat");
      localStorage.removeItem("rm_weather_lon");
    } else if (save && lat !== null && lon !== null) {
      localStorage.removeItem("rm_weather_city");
      localStorage.setItem("rm_weather_lat", String(lat));
      localStorage.setItem("rm_weather_lon", String(lon));
    }
  } catch (err) {
    if (latestWeather) {
      renderWeather(latestWeather);
      showToast(err.message || "Location not found — try your city or district name.", { type: "error" });
    } else {
      document.getElementById("weatherCondEn").textContent = "Location not found";
      document.getElementById("weatherVerdictEn").textContent = err.message || "Could not load live weather.";
    }
  }
}

weatherSearchForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const city = weatherCityInput.value.trim();
  if (!city) return;
  document.getElementById("weatherCondEn").textContent = "Loading...";
  await loadWeather({ city, save: true });
});

weatherGeoBtn.addEventListener("click", () => {
  if (!navigator.geolocation) {
    showToast("GPS not available in this browser — enter your town name.", { type: "error" });
    return;
  }
  document.getElementById("weatherCondEn").textContent = "Detecting location...";
  navigator.geolocation.getCurrentPosition(
    (pos) => loadWeather({ lat: pos.coords.latitude, lon: pos.coords.longitude, save: true }),
    () => showToast("Location permission denied — enter your town name instead.", { type: "error" }),
    { timeout: 8000 }
  );
});

weatherSpeakBtn.addEventListener("click", () => {
  if (!latestWeather) return;
  fetchAndPlayTTS(
    {
      reply_telugu: latestWeather.voice_summary_telugu,
      reply_tenglish: latestWeather.voice_summary_tenglish,
      reply_text: latestWeather.voice_summary_tenglish,
    },
    { forcePlay: true }
  );
});

// --- Boot ---
async function boot() {
  applyPrefsToUI();
  await loadProfiles();
  await Promise.all([
    refreshDashboard(),
    loadChatHistory(),
    (!activeProfile || activeProfile.weather_mode !== "compact") ? loadWeather() : Promise.resolve(),
  ]);
}
boot();
