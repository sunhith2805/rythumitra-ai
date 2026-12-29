const API_BASE = "http://127.0.0.1:8000";
let mediaRecorder = null;
let audioChunks = [];
let expenseChart = null;
let cropChart = null;
let isRecording = false;
let lastSpoken = { text: "Namaskaram! Tell me your farming expenses, sales, or crop losses.", lang: "tenglish", audioBase64: null };

const BUDGET_STORAGE_KEY = "rythumitra_crop_budgets";
let latestCropBreakdown = [];

const micBtn = document.getElementById("micBtn");
const statusText = document.getElementById("statusText");
const textInput = document.getElementById("textInput");
const sendBtn = document.getElementById("sendBtn");
const langSelect = document.getElementById("langSelect");
const seedBtn = document.getElementById("seedBtn");
const exportCsvLink = document.getElementById("exportCsvLink");
const replayBtn = document.getElementById("replayBtn");
const budgetForm = document.getElementById("budgetForm");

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

  // Crop Profit vs. Expense Chart
  latestCropBreakdown = data.crop_breakdown || [];
  renderCropChart(latestCropBreakdown);
  renderBudgets(latestCropBreakdown);
}

function renderCropChart(cropBreakdown) {
  const cropCanvas = document.getElementById("cropChart");
  const cropEmpty = document.getElementById("cropChartEmpty");
  if (!cropCanvas || !cropEmpty) return;

  if (!cropBreakdown || cropBreakdown.length === 0) {
    cropEmpty.classList.remove("hidden");
    if (cropChart) {
      cropChart.destroy();
      cropChart = null;
    }
    return;
  }
  cropEmpty.classList.add("hidden");

  if (typeof Chart === "undefined") return;
  const ctx = cropCanvas.getContext("2d");
  if (cropChart) cropChart.destroy();

  cropChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels: cropBreakdown.map((c) => c.crop),
      datasets: [
        {
          label: "Sales (₹)",
          data: cropBreakdown.map((c) => c.sales),
          backgroundColor: "#2e7d32",
          borderRadius: 5,
        },
        {
          label: "Expenses (₹)",
          data: cropBreakdown.map((c) => c.expenses),
          backgroundColor: "#d97706",
          borderRadius: 5,
        },
        {
          label: "Net Profit (₹)",
          data: cropBreakdown.map((c) => c.net_profit),
          backgroundColor: "#1565c0",
          borderRadius: 5,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        tooltip: {
          callbacks: {
            label: (context) => ` ${context.dataset.label}: ${formatINR(context.raw)}`,
          },
        },
      },
      scales: {
        y: {
          ticks: {
            callback: (value) => formatINR(value),
          },
        },
      },
    },
  });
}

function loadBudgets() {
  try {
    return JSON.parse(localStorage.getItem(BUDGET_STORAGE_KEY) || "{}");
  } catch (e) {
    return {};
  }
}

function saveBudgets(budgets) {
  localStorage.setItem(BUDGET_STORAGE_KEY, JSON.stringify(budgets));
}

function removeBudget(cropName) {
  const budgets = loadBudgets();
  delete budgets[cropName];
  saveBudgets(budgets);
  renderBudgets(latestCropBreakdown);
}

function renderBudgets(cropBreakdown) {
  const container = document.getElementById("budgetList");
  if (!container) return;

  const budgets = loadBudgets();
  const entries = Object.entries(budgets);
  if (!entries.length) {
    container.innerHTML = `<p class="empty-msg">No crop budgets set yet. Set a limit above (e.g., Paddy — ₹20,000).</p>`;
    return;
  }

  const spentMap = {};
  (cropBreakdown || []).forEach((c) => {
    spentMap[String(c.crop).toLowerCase()] = Number(c.expenses || 0);
  });

  container.innerHTML = entries
    .map(([cropName, limitVal]) => {
      const limit = Number(limitVal) || 1;
      const spent = spentMap[cropName.toLowerCase()] || 0;
      const rawPct = Math.round((spent / limit) * 100);
      const barPct = Math.min(rawPct, 100);

      let state = "ok";
      let note = `On track — ${formatINR(Math.max(limit - spent, 0))} remaining.`;
      if (rawPct >= 100) {
        state = "danger";
        note = `Budget exceeded by ${formatINR(spent - limit)}! Avoid extra spending.`;
      } else if (rawPct >= 90) {
        state = "danger";
        note = `Alert: ${rawPct}% used — almost at limit!`;
      } else if (rawPct >= 75) {
        state = "warn";
        note = `Caution: ${rawPct}% of budget used.`;
      }

      return `<div class="budget-item">
        <div class="budget-meta">
          <strong>${escapeHtml(cropName)}</strong>
          <div class="budget-actions">
            <span>${formatINR(spent)} / ${formatINR(limit)} (${rawPct}%)</span>
            <button class="del-btn" type="button" onclick="removeBudget('${escapeHtml(cropName).replace(/'/g, "\\'")}')">Remove</button>
          </div>
        </div>
        <div class="budget-track">
          <div class="budget-fill ${state}" style="width: ${barPct}%"></div>
        </div>
        <div class="budget-alert ${state}">${note}</div>
      </div>`;
    })
    .join("");
}

function speakLastReply() {
  if (lastSpoken.audioBase64) {
    const audio = new Audio("data:audio/wav;base64," + lastSpoken.audioBase64);
    audio.play().catch(() => {});
    return;
  }
  if (lastSpoken.text && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(lastSpoken.text);
    utter.lang = lastSpoken.lang === "telugu" ? "te-IN" : "en-IN";
    window.speechSynthesis.speak(utter);
  }
}

function showReplyAndSpeak(res) {
  const teluguEl = document.getElementById("replyTelugu");
  const tenglishEl = document.getElementById("replyTenglish");

  const replyTelugu = res.reply_telugu || (res.language === "telugu" ? res.reply_text : "");
  const replyTenglish = res.reply_tenglish || (res.language !== "telugu" ? res.reply_text : "");

  // Only show each line when it has distinct content (no duplicate text)
  if (replyTelugu) {
    teluguEl.textContent = replyTelugu;
    teluguEl.classList.remove("hidden");
  } else {
    teluguEl.textContent = "";
    teluguEl.classList.add("hidden");
  }

  if (replyTenglish && replyTenglish !== replyTelugu) {
    tenglishEl.textContent = replyTenglish;
    tenglishEl.classList.remove("hidden");
  } else {
    tenglishEl.textContent = "";
    tenglishEl.classList.add("hidden");
  }

  // Safety fallback if both ended up empty
  if (!replyTelugu && !replyTenglish && res.reply_text) {
    tenglishEl.textContent = res.reply_text;
    tenglishEl.classList.remove("hidden");
  }

  lastSpoken = {
    text: res.reply_telugu || res.reply_text || res.reply_tenglish || "",
    lang: res.language || "tenglish",
    audioBase64: res.audio_base64 || null,
  };
  speakLastReply();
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
      crop_breakdown: summary.crop_breakdown || [],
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

if (replayBtn) {
  replayBtn.addEventListener("click", speakLastReply);
}

if (budgetForm) {
  budgetForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const cropInput = document.getElementById("budgetCrop");
    const limitInput = document.getElementById("budgetLimit");
    const cropName = (cropInput.value || "").trim();
    const limitVal = parseFloat(limitInput.value);
    if (!cropName || !(limitVal > 0)) return;

    const budgets = loadBudgets();
    budgets[cropName] = limitVal;
    saveBudgets(budgets);
    cropInput.value = "";
    limitInput.value = "";
    renderBudgets(latestCropBreakdown);
    statusText.textContent = `Budget set: ${cropName} — ${formatINR(limitVal)}`;
  });
}

window.deleteRecord = deleteRecord;
window.removeBudget = removeBudget;
fetchDashboard();
