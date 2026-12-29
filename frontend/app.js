// Configure API_BASE if deploying frontend separately on Vercel:
// const API_BASE = "https://your-backend-url.onrender.com";
const API_BASE = "";

// --- State ---
let currentFilter = "";
let currentSearch = "";
let latestSummary = null;
let lastTransactions = [];
let activeAudio = null;
let expenseChartInstance = null;
let cropChartInstance = null;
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

// --- Quick Chips per Language ---
const CHIP_SETS = {
  telugu: [
    { label: "+ యూరియా ₹3,000", text: "ఈరోజు ఎరువులకు 3000 రూపాయలు ఖర్చు పెట్టాను" },
    { label: "+ వరి అమ్మకం 10 క్విం.", text: "10 quintals vari ammanu, quintal ki 2200 rupees" },
    { label: "+ మిర్చి నష్టం ₹3,000", text: "వర్షం వల్ల మిర్చి పంటకు 3000 రూపాయలు నష్టం" },
    { label: "? మొత్తం అంచనా", text: "నా మొత్తం ఖర్చు, అమ్మకాలు, అంచనా ఆదాయం ఎంత?" },
  ],
  tenglish: [
    { label: "+ Urea ₹3,000", text: "Paddy urea ki 3000 pettanu" },
    { label: "+ Paddy Sale 10q", text: "10 quintals vari ammanu, quintal ki 2200 rupees" },
    { label: "+ Chilli Loss ₹3,000", text: "Varsham valla Chilli ki 3000 nashtam" },
    { label: "? Est. Profit", text: "Na total kharchu, ammakalu, mariyu net income entha?" },
  ],
  english: [
    { label: "+ Fertilizer ₹3,000", text: "Spent 3000 on paddy fertilizers today" },
    { label: "+ Paddy Sale 10q", text: "Sold 10 quintals paddy at 2200 per quintal" },
    { label: "+ Crop Loss ₹3,000", text: "Rain damaged chilli crop, loss 3000 rupees" },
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

// --- Audio Playback (Auto-detect WAV vs Deepgram Flux MP3) ---
function stopSpeaking() {
  if (activeAudio) {
    activeAudio.pause();
    activeAudio = null;
  }
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  if (!isRecording) setOrbState("ready");
}

function speakText(text, language, audioBase64 = null, forcePlay = false) {
  if (!prefs.autoSpeak && !forcePlay) return;
  stopSpeaking();

  if (audioBase64) {
    const mime = audioBase64.startsWith("UklGR") ? "audio/wav" : "audio/mpeg";
    const audio = new Audio(`data:${mime};base64,` + audioBase64);
    activeAudio = audio;
    setOrbState("speaking");
    audio.onended = () => {
      if (activeAudio === audio) {
        activeAudio = null;
        if (!isRecording) setOrbState("ready");
      }
    };
    audio.onerror = () => {
      if (activeAudio === audio) {
        activeAudio = null;
        if (!isRecording) setOrbState("ready");
      }
    };
    audio.play().catch(() => {
      activeAudio = null;
      if (!isRecording) setOrbState("ready");
    });
    return;
  }

  if (!("speechSynthesis" in window) || !text) return;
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
    if (!res.ok) return;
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
  const language = prefs.language;
  if (!skipUserBubble) appendUserBubble(text, sourceLabel);
  setOrbState("thinking");

  try {
    const res = await fetch(`${API_BASE}/api/assistant`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        language,
        voice: prefs.voice,
        speed: prefs.speed,
        speak_telugu: prefs.speakTelugu,
        confirmed,
        include_audio: false,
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

async function uploadVoiceBlob(blob) {
  setOrbState("thinking", "Transcribing...", "Deepgram Nova-3 listening");
  const formData = new FormData();
  formData.append("audio", blob, "recording.webm");
  formData.append("language", prefs.language);
  formData.append("voice", prefs.voice);
  formData.append("speed", String(prefs.speed));
  formData.append("speak_telugu", String(prefs.speakTelugu));
  formData.append("include_audio", "false");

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
  currentBillItems = (data.items || []).map((item) => ({
    selected: true,
    tx_type: item.tx_type || "expense",
    category: mapBackendCategory(item.category),
    crop: item.crop_name || "General",
    amount: Number(item.amount || 0),
    description: item.description || "",
  }));

  const headerHtml = `
    <div class="bill-preview">
      <img src="${previewUrl}" alt="Uploaded bill preview" />
      <div>
        <strong>${escapeHtml(data.vendor || "Scanned Farm Bill / Diary")}</strong>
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
    row.innerHTML = `
      <input type="checkbox" checked data-idx="${idx}" />
      <input type="text" value="${escapeHtml(item.description)}" data-field="description" data-idx="${idx}" placeholder="Description" />
      <select data-field="category" data-idx="${idx}">
        ${["Fertilizer", "Seeds", "Pesticide", "Labor", "Irrigation", "Machinery", "Transport", "Crop Sale", "General"]
          .map((c) => `<option value="${c}" ${c === item.category ? "selected" : ""}>${c}</option>`)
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
  const map = {
    fertilizers: "Fertilizer",
    seeds: "Seeds",
    labour: "Labor",
    irrigation: "Irrigation",
    transportation: "Transport",
    other: "General",
  };
  return map[String(cat || "").toLowerCase()] || "General";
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
          tx_type: i.tx_type,
          amount: Number(i.amount),
          category: i.category,
          crop: i.crop || "General",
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
            label: "Sales",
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
          legend: { position: "bottom", labels: { boxWidth: 11, font: { family: "Plus Jakarta Sans", size: 11 } } },
          tooltip: {
            callbacks: { label: (ctx) => ` ${ctx.dataset.label}: ${formatINR(ctx.raw)}` },
          },
        },
        scales: {
          y: {
            beginAtZero: true,
            ticks: { callback: (v) => "₹" + Number(v).toLocaleString("en-IN") },
          },
        },
      },
    });
  }
}

// --- Data Loaders ---
async function loadSummary() {
  const res = await fetch(`${API_BASE}/api/summary`);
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
    const res = await fetch(`${API_BASE}/api/insights`);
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
  if (currentFilter) params.set("tx_type", currentFilter);
  if (currentSearch.trim()) params.set("search", currentSearch.trim());
  const qs = params.toString();
  const res = await fetch(`${API_BASE}/api/transactions${qs ? "?" + qs : ""}`);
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

async function refreshDashboard() {
  await Promise.all([loadSummary(), loadTransactions(), loadInsights()]);
}

function renderQuickChips() {
  const chips = CHIP_SETS[prefs.language] || CHIP_SETS.tenglish;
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
    const res = await fetch(`${API_BASE}/api/chat-history?limit=6`);
    const logs = await res.json();
    if (!logs.length) return;
    logs.forEach((log) => {
      appendUserBubble(log.user_message, "Previous");
      const wrap = document.createElement("div");
      wrap.className = "chat-msg bot";
      wrap.innerHTML = `
        <div class="msg-avatar">RM</div>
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

// --- WhatsApp Share Summary ---
shareBtn.addEventListener("click", async () => {
  if (!latestSummary) await loadSummary();
  const s = latestSummary || {};
  const text = [
    "🌾 *RythuMitra AI — Farm Summary*",
    `• Sales Revenue: ${formatINR(s.total_sales)}`,
    `• Total Expenses: ${formatINR(s.total_expenses)}`,
    `• Est. Net Result: ${formatINR(s.net_profit)} _(estimate only)_`,
    `• Crop Losses (separate): ${formatINR(s.total_losses)}`,
    "",
    `మొత్తం అమ్మకాలు: ${formatINR(s.total_sales)} | ఖర్చులు: ${formatINR(s.total_expenses)}`,
    `అంచనా నికర ఆదాయం: ${formatINR(s.net_profit)} (పంట నష్టం విడిగా)`,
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
  await fetch(`${API_BASE}/api/chat-history/clear`, { method: "POST" });
  chatFeed.innerHTML = `
    <div class="chat-msg bot welcome-msg">
      <div class="msg-avatar">RM</div>
      <div class="msg-body">
        <p class="msg-te telugu">నమస్కారం! కొత్త సంభాషణ ప్రారంభించబడింది. మీ పంట ఖర్చులు లేదా అమ్మకాలు చెప్పండి.</p>
        <p class="msg-ten">Namaskaram! Fresh conversation started. Tell me an expense, sale, or loss.</p>
      </div>
    </div>`;
  showToast("Chat history cleared");
});

manualForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    tx_type: document.getElementById("txType").value,
    amount: parseFloat(document.getElementById("txAmount").value),
    crop: document.getElementById("txCrop").value.trim() || "General",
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
  document.getElementById("txCrop").value = "Paddy";
  showToast(`Saved ${payload.tx_type}: ${formatINR(payload.amount)} (${payload.crop})`);
  await refreshDashboard();
});

seedBtn.addEventListener("click", async () => {
  const res = await fetch(`${API_BASE}/api/seed-demo`, { method: "POST" });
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
  if (e.key === "Escape") {
    closeBillModalFn();
    closeEditModalFn();
    voicePopover.classList.add("hidden");
  }
});

// --- Boot ---
applyPrefsToUI();
refreshDashboard();
loadChatHistory();
