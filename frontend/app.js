// Configure API_BASE if deploying frontend separately on Vercel:
// const API_BASE = "https://your-backend-url.onrender.com";
const API_BASE = "";

let currentFilter = "";

const langSelect = document.getElementById("langSelect");
const micBtn = document.getElementById("micBtn");
const micBtnText = document.getElementById("micBtnText");
const micStatus = document.getElementById("micStatus");
const chatForm = document.getElementById("chatForm");
const chatInput = document.getElementById("chatInput");
const assistantReply = document.getElementById("assistantReply");
const replyText = document.getElementById("replyText");
const manualForm = document.getElementById("manualForm");
const seedBtn = document.getElementById("seedBtn");

function formatINR(value) {
  return "₹" + Number(value || 0).toLocaleString("en-IN", { maximumFractionDigits: 0 });
}

function speakText(text, language, audioBase64 = null) {
  if (audioBase64) {
    // WAV ("RIFF") starts with "UklGR" in base64; Deepgram Flux TTS returns MP3
    const mime = audioBase64.startsWith("UklGR") ? "audio/wav" : "audio/mpeg";
    const audio = new Audio(`data:${mime};base64,` + audioBase64);
    audio.play().catch(() => {});
    return;
  }
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = language === "telugu" ? "te-IN" : "en-IN";
  window.speechSynthesis.speak(utter);
}

async function sendToAssistant(text) {
  const language = langSelect.value;
  micStatus.textContent = "Thinking...";

  try {
    const res = await fetch(`${API_BASE}/api/assistant`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, language }),
    });
    const data = await res.json();

    assistantReply.classList.remove("hidden");
    replyText.textContent = data.reply_text || "Done!";
    speakText(data.reply_text, language, data.audio_base64);

    await refreshDashboard();
    micStatus.textContent = "Ready";
  } catch (err) {
    micStatus.textContent = "Error";
    alert("Could not reach backend server. Make sure uvicorn is running.");
  }
}

// Browser Web Speech API (Works free with zero API keys!)
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;

if (SpeechRecognition) {
  recognition = new SpeechRecognition();
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;

  recognition.onstart = () => {
    micBtn.classList.add("listening");
    micBtnText.textContent = "Listening...";
    micStatus.textContent = "Listening";
  };

  recognition.onend = () => {
    micBtn.classList.remove("listening");
    micBtnText.textContent = "Tap to Speak";
  };

  recognition.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    chatInput.value = transcript;
    sendToAssistant(transcript);
  };

  recognition.onerror = () => {
    micStatus.textContent = "Mic Error";
  };
}

micBtn.addEventListener("click", () => {
  if (!recognition) {
    alert("Voice input requires Chrome or Edge browser. You can also type below.");
    return;
  }
  recognition.lang = langSelect.value === "telugu" ? "te-IN" : "en-IN";
  recognition.start();
});

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = chatInput.value.trim();
  if (!text) return;
  sendToAssistant(text);
  chatInput.value = "";
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    const text = chip.getAttribute("data-text");
    chatInput.value = text;
    sendToAssistant(text);
  });
});

manualForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    tx_type: document.getElementById("txType").value,
    amount: parseFloat(document.getElementById("txAmount").value),
    crop: document.getElementById("txCrop").value.trim() || "General",
    category: document.getElementById("txCategory").value,
    description: document.getElementById("txDesc").value.trim(),
    language: langSelect.value,
  };

  await fetch(`${API_BASE}/api/transactions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  manualForm.reset();
  document.getElementById("txCrop").value = "Paddy";
  await refreshDashboard();
});

seedBtn.addEventListener("click", async () => {
  await fetch(`${API_BASE}/api/seed-demo`, { method: "POST" });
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

async function deleteTx(id) {
  await fetch(`${API_BASE}/api/transactions/${id}`, { method: "DELETE" });
  await refreshDashboard();
}

async function loadSummary() {
  const res = await fetch(`${API_BASE}/api/summary`);
  const data = await res.json();

  document.getElementById("kpiSales").textContent = formatINR(data.total_sales);
  document.getElementById("kpiExpenses").textContent = formatINR(data.total_expenses);
  document.getElementById("kpiLosses").textContent = formatINR(data.total_losses);
  document.getElementById("kpiProfit").textContent = formatINR(data.net_profit);

  // Category Bars
  const barsEl = document.getElementById("categoryBars");
  const entries = Object.entries(data.expense_by_category || {});
  if (entries.length === 0) {
    barsEl.innerHTML = `<p class="empty-state">No expenses recorded yet.</p>`;
  } else {
    const maxVal = Math.max(...entries.map(([, v]) => v), 1);
    barsEl.innerHTML = entries
      .map(([cat, val]) => {
        const pct = Math.round((val / maxVal) * 100);
        return `
          <div class="bar-row">
            <div class="bar-meta">
              <span>${cat}</span>
              <strong>${formatINR(val)}</strong>
            </div>
            <div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div>
          </div>`;
      })
      .join("");
  }

  // Crop Breakdown
  const cropEl = document.getElementById("cropBreakdown");
  if (!data.crop_breakdown || data.crop_breakdown.length === 0) {
    cropEl.innerHTML = `<p class="empty-state">No crop data yet.</p>`;
  } else {
    cropEl.innerHTML = data.crop_breakdown
      .map((c) => {
        const color = c.net_profit >= 0 ? "#15803d" : "#dc2626";
        return `
          <div class="crop-item">
            <span><strong>${c.crop}</strong> (Sales: ${formatINR(c.sales)} | Exp: ${formatINR(c.expenses)})</span>
            <strong style="color:${color}">${formatINR(c.net_profit)}</strong>
          </div>`;
      })
      .join("");
  }
}

async function loadTransactions() {
  const url = currentFilter
    ? `${API_BASE}/api/transactions?tx_type=${currentFilter}`
    : `${API_BASE}/api/transactions`;
  const res = await fetch(url);
  const items = await res.json();

  const tbody = document.getElementById("txTableBody");
  if (!items.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="empty-state">No records yet. Use the mic or click "Load Demo".</td></tr>`;
    return;
  }

  tbody.innerHTML = items
    .map(
      (tx) => `
      <tr>
        <td><span class="badge ${tx.tx_type}">${tx.tx_type}</span></td>
        <td>${tx.crop}</td>
        <td>${tx.category}</td>
        <td>${tx.description || "-"}</td>
        <td class="right"><strong>${formatINR(tx.amount)}</strong></td>
        <td class="right"><button class="del-btn" onclick="deleteTx(${tx.id})">Delete</button></td>
      </tr>`
    )
    .join("");
}

async function refreshDashboard() {
  await Promise.all([loadSummary(), loadTransactions()]);
}

window.deleteTx = deleteTx;
refreshDashboard();
