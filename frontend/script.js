const API_BASE = "http://127.0.0.1:8000";
let mediaRecorder = null;
let audioChunks = [];
let expenseChart = null;
let isRecording = false;

const micBtn = document.getElementById("micBtn");
const statusText = document.getElementById("statusText");
const textInput = document.getElementById("textInput");
const sendBtn = document.getElementById("sendBtn");
const langSelect = document.getElementById("langSelect");
const seedBtn = document.getElementById("seedBtn");
const exportCsvLink = document.getElementById("exportCsvLink");

if (exportCsvLink) {
  exportCsvLink.href = `${API_BASE}/api/export/csv`;
}

function formatINR(num) {
  return "₹" + Number(num || 0).toLocaleString("en-IN", { maximumFractionDigits: 0 });
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderDashboard(data) {
  const totalExpenses = data.total_expenses ?? 0;
  const totalRevenue = data.total_sales_revenue ?? data.total_sales ?? 0;
  const netResult = data.estimated_net_result ?? data.net_profit ?? (totalRevenue - totalExpenses);
  const expenses = data.expenses || [];
  const sales = data.sales || [];
  const losses = data.losses || [];
  const lossCount = data.farmer_reported_losses_count ?? losses.length;

  document.getElementById("totalExpenses").textContent = formatINR(totalExpenses);
  document.getElementById("totalRevenue").textContent = formatINR(totalRevenue);
  document.getElementById("netResult").textContent = formatINR(netResult);
  document.getElementById("lossCount").textContent = lossCount;

  const netEl = document.getElementById("netResult");
  netEl.style.color = netResult >= 0 ? "#1b5e20" : "#c62828";

  const expenseRows = document.getElementById("expenseRows");
  if (!expenses.length) {
    expenseRows.innerHTML = `<tr><td colspan="5" class="empty-cell">No expenses recorded yet.</td></tr>`;
  } else {
    expenseRows.innerHTML = expenses
      .map(
        (e) => `<tr>
          <td>${escapeHtml(e.category || "General")}</td>
          <td>${escapeHtml(e.crop || "General")}</td>
          <td><strong>${formatINR(e.amount)}</strong></td>
          <td>${escapeHtml(e.description || "-")}</td>
          <td class="action-col">${e.id ? `<button class="del-btn" type="button" onclick="deleteRecord(${e.id})">Delete</button>` : "-"}</td>
        </tr>`
      )
      .join("");
  }

  const saleRows = document.getElementById("saleRows");
  if (!sales.length) {
    saleRows.innerHTML = `<tr><td colspan="5" class="empty-cell">No sales recorded yet.</td></tr>`;
  } else {
    saleRows.innerHTML = sales
      .map(
        (s) => `<tr>
          <td>${escapeHtml(s.crop_name || s.crop || "General")}</td>
          <td>${escapeHtml(s.category || "Crop Sale")}</td>
          <td><strong>${formatINR(s.total_revenue ?? s.amount)}</strong></td>
          <td>${escapeHtml(s.description || "-")}</td>
          <td class="action-col">${s.id ? `<button class="del-btn" type="button" onclick="deleteRecord(${s.id})">Delete</button>` : "-"}</td>
        </tr>`
      )
      .join("");
  }

  const lossRows = document.getElementById("lossRows");
  if (!losses.length) {
    lossRows.innerHTML = `<tr><td colspan="5" class="empty-cell">No crop losses reported.</td></tr>`;
  } else {
    lossRows.innerHTML = losses
      .map(
        (l) => `<tr>
          <td>${escapeHtml(l.crop_name || l.crop || "General")}</td>
          <td>${escapeHtml(l.reason || l.category || "Crop Loss")}</td>
          <td><strong>${formatINR(l.amount ?? 0)}</strong></td>
          <td>${escapeHtml(l.description || l.verification_status || "Farmer-reported")}</td>
          <td class="action-col">${l.id ? `<button class="del-btn" type="button" onclick="deleteRecord(${l.id})">Delete</button>` : "-"}</td>
        </tr>`
      )
      .join("");
  }

  const breakdown = data.expense_breakdown || data.expense_by_category || {};
  const labels = Object.keys(breakdown);
  const values = Object.values(breakdown);
  const canvas = document.getElementById("expenseChart");
  const chartEmpty = document.getElementById("chartEmpty");

  if (labels.length === 0) {
    chartEmpty.classList.remove("hidden");
  } else {
    chartEmpty.classList.add("hidden");
  }

  if (typeof Chart !== "undefined" && canvas) {
    const ctx = canvas.getContext("2d");
    if (expenseChart) expenseChart.destroy();
    expenseChart = new Chart(ctx, {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label: "Expenses (₹)",
            data: values,
            backgroundColor: "#2e7d32",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (context) => ` ${formatINR(context.raw)}`,
            },
          },
        },
        scales: {
          y: {
            beginAtZero: true,
            ticks: {
              callback: (value) => formatINR(value),
            },
          },
        },
      },
    });
  }
}

function showReplyAndSpeak(res) {
  const teluguEl = document.getElementById("replyTelugu");
  const tenglishEl = document.getElementById("replyTenglish");

  const replyTelugu = res.reply_telugu || (res.language === "telugu" ? res.reply_text : "");
  const replyTenglish = res.reply_tenglish || (res.language !== "telugu" ? res.reply_text : "");

  if (replyTelugu) {
    teluguEl.textContent = replyTelugu;
    teluguEl.classList.remove("hidden");
  } else if (res.reply_text) {
    teluguEl.textContent = res.reply_text;
    teluguEl.classList.remove("hidden");
  }

  if (replyTenglish) {
    tenglishEl.textContent = replyTenglish;
    tenglishEl.classList.remove("hidden");
  } else {
    tenglishEl.textContent = "";
    tenglishEl.classList.add("hidden");
  }

  if (res.audio_base64) {
    const audio = new Audio("data:audio/wav;base64," + res.audio_base64);
    audio.play().catch(() => {});
    return;
  }

  const spokenText = res.reply_telugu || res.reply_text || res.reply_tenglish;
  if (spokenText && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(spokenText);
    utter.lang = res.language === "telugu" ? "te-IN" : "en-IN";
    window.speechSynthesis.speak(utter);
  }
}

async function fetchDashboard() {
  try {
    const [summaryRes, txRes] = await Promise.all([
      fetch(`${API_BASE}/api/summary`),
      fetch(`${API_BASE}/api/transactions`),
    ]);

    if (!summaryRes.ok || !txRes.ok) {
      throw new Error("Failed to load dashboard data");
    }

    const summary = await summaryRes.json();
    const transactions = await txRes.json();

    const expenses = transactions.filter((t) => t.tx_type === "expense");
    const sales = transactions.filter((t) => t.tx_type === "sale");
    const losses = transactions.filter((t) => t.tx_type === "loss");

    renderDashboard({
      total_expenses: summary.total_expenses,
      total_sales: summary.total_sales,
      net_profit: summary.net_profit,
      expense_by_category: summary.expense_by_category,
      expenses,
      sales,
      losses,
      farmer_reported_losses_count: losses.length,
    });
  } catch (err) {
    statusText.textContent = "Backend offline — start server on http://127.0.0.1:8000";
  }
}

async function sendTextMessage(text) {
  const trimmed = (text || "").trim();
  if (!trimmed) return;

  statusText.textContent = "Thinking...";
  sendBtn.disabled = true;

  try {
    const res = await fetch(`${API_BASE}/api/assistant`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text: trimmed,
        language: langSelect ? langSelect.value : "tenglish",
      }),
    });

    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }

    const data = await res.json();
    showReplyAndSpeak(data);
    await fetchDashboard();
    statusText.textContent = "Saved! Ready to listen...";
    textInput.value = "";
  } catch (err) {
    statusText.textContent = "Could not reach backend server at http://127.0.0.1:8000";
  } finally {
    sendBtn.disabled = false;
  }
}

async function deleteRecord(id) {
  try {
    const res = await fetch(`${API_BASE}/api/transactions/${id}`, {
      method: "DELETE",
    });
    if (!res.ok) throw new Error("Delete failed");
    await fetchDashboard();
    statusText.textContent = "Record deleted.";
  } catch (err) {
    statusText.textContent = "Could not delete record.";
  }
}

// Browser Web Speech API fallback when server-side STT keys are not configured
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;

function startBrowserSpeechFallback() {
  if (!SpeechRecognition) {
    statusText.textContent = "No STT key configured. Please use Chrome/Edge or type below.";
    return;
  }
  recognition = new SpeechRecognition();
  recognition.lang = langSelect && langSelect.value === "telugu" ? "te-IN" : "en-IN";
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;

  recognition.onstart = () => {
    isRecording = true;
    micBtn.classList.add("recording");
    micBtn.textContent = "Listening... (Tap to stop)";
    statusText.textContent = "Listening via browser mic...";
  };

  recognition.onend = () => {
    isRecording = false;
    micBtn.classList.remove("recording");
    micBtn.textContent = "Tap & Speak (Telugu / Tenglish)";
  };

  recognition.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    textInput.value = transcript;
    sendTextMessage(transcript);
  };

  recognition.onerror = () => {
    statusText.textContent = "Microphone error. Please check permission or type below.";
  };

  recognition.start();
}

async function uploadRecordedAudio(blob) {
  statusText.textContent = "Processing voice...";
  const formData = new FormData();
  formData.append("audio", blob, "recording.webm");
  formData.append("language", langSelect ? langSelect.value : "tenglish");

  try {
    const res = await fetch(`${API_BASE}/api/voice`, {
      method: "POST",
      body: formData,
    });

    if (!res.ok) {
      throw new Error("Server transcription unavailable");
    }

    const data = await res.json();
    if (data.transcript) {
      textInput.value = data.transcript;
    }
    showReplyAndSpeak(data.assistant || data);
    await fetchDashboard();
    statusText.textContent = "Done! Ready to listen...";
  } catch (err) {
    statusText.textContent = "Server voice key not set — switching to browser speech...";
    startBrowserSpeechFallback();
  }
}

async function toggleRecording() {
  if (isRecording) {
    if (mediaRecorder && mediaRecorder.state !== "inactive") {
      mediaRecorder.stop();
    } else if (recognition) {
      recognition.stop();
    }
    return;
  }

  // Prefer MediaRecorder -> POST /api/voice (Member 3 spec)
  if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia && typeof MediaRecorder !== "undefined") {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      audioChunks = [];
      mediaRecorder = new MediaRecorder(stream);

      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) audioChunks.push(event.data);
      };

      mediaRecorder.onstop = () => {
        isRecording = false;
        micBtn.classList.remove("recording");
        micBtn.textContent = "Tap & Speak (Telugu / Tenglish)";
        stream.getTracks().forEach((track) => track.stop());
        const audioBlob = new Blob(audioChunks, { type: "audio/webm" });
        uploadRecordedAudio(audioBlob);
      };

      mediaRecorder.start();
      isRecording = true;
      micBtn.classList.add("recording");
      micBtn.textContent = "Stop Recording";
      statusText.textContent = "Listening... Tap again when finished.";
      return;
    } catch (err) {
      statusText.textContent = "Microphone access denied. Please allow mic permission.";
      return;
    }
  }

  startBrowserSpeechFallback();
}

micBtn.addEventListener("click", toggleRecording);

sendBtn.addEventListener("click", () => sendTextMessage(textInput.value));

textInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    sendTextMessage(textInput.value);
  }
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    const prompt = chip.getAttribute("data-text");
    textInput.value = prompt;
    sendTextMessage(prompt);
  });
});

if (seedBtn) {
  seedBtn.addEventListener("click", async () => {
    try {
      const res = await fetch(`${API_BASE}/api/seed-demo`, { method: "POST" });
      const data = await res.json();
      statusText.textContent = data.message || "Demo data loaded!";
      await fetchDashboard();
    } catch (err) {
      statusText.textContent = "Could not load demo data. Is the backend running?";
    }
  });
}

window.deleteRecord = deleteRecord;
fetchDashboard();
