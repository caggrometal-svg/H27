(() => {
  "use strict";

  const API_BASE = (location.protocol === "capacitor:" || (location.hostname === "localhost" && !location.port))
    ? "https://h27.onrender.com"
    : location.origin;

  const $ = (id) => document.getElementById(id);
  const form = $("chat-form");
  const messageInput = $("message");
  const conversation = $("conversation");
  const pending = $("pending");
  const sendButton = $("send");
  const status = $("status");
  const statusText = $("status-text");
  const modal = $("settings-modal");
  const providerInput = $("provider");
  const modelInput = $("model");
  const keyInput = $("api-key");

  let history = [];
  try { history = JSON.parse(localStorage.getItem("h27_history") || "[]"); } catch (_) { history = []; }

  const modelDefaults = {
    pollinations: "openai/gpt-oss-20b",
    groq: "llama-3.3-70b-versatile",
    openrouter: "openai/gpt-oss-20b:free",
    openai: "gpt-4o-mini",
    together: "meta-llama/Llama-3.3-70B-Instruct-Turbo"
  };

  function setStatus(text, mode) {
    statusText.textContent = text;
    status.className = "status" + (mode ? " " + mode : "");
  }

  function saveHistory() {
    try { localStorage.setItem("h27_history", JSON.stringify(history.slice(-30))); } catch (_) {}
  }

  function appendMessage(role, content, sources, confidence, hasPerspective) {
    const item = document.createElement("article");
    item.className = "message " + role;
    const meta = document.createElement("div");
    meta.className = "message-meta";
    const name = document.createElement("span");
    name.textContent = role === "user" ? "CONSULTA" : "H27";
    meta.appendChild(name);

    if (role === "assistant" && hasPerspective) {
      const badge = document.createElement("span");
      badge.className = "perspective-label";
      badge.textContent = "PERSPECTIVA H27";
      meta.appendChild(badge);
    }

    const body = document.createElement("div");
    body.className = "message-body";
    body.textContent = content;
    item.appendChild(meta);
    item.appendChild(body);

    if (role === "assistant" && Array.isArray(sources) && sources.length) {
      const sourceBox = document.createElement("div");
      sourceBox.className = "sources";
      const title = document.createElement("div");
      title.className = "sources-title";
      title.textContent = "FUENTES RECUPERADAS";
      sourceBox.appendChild(title);
      sources.forEach((source, index) => {
        const link = document.createElement("a");
        link.className = "source-link";
        link.href = source.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = (index + 1) + ". " + (source.title || source.url);
        const detail = document.createElement("span");
        detail.textContent = source.description || source.url;
        link.appendChild(detail);
        sourceBox.appendChild(link);
      });
      item.appendChild(sourceBox);
    }

    if (role === "assistant" && confidence) {
      const confidenceNote = document.createElement("div");
      confidenceNote.className = "confidence";
      confidenceNote.textContent = "CONFIANZA: " + confidence.toUpperCase();
      item.appendChild(confidenceNote);
    }

    conversation.appendChild(item);
    item.scrollIntoView({ behavior: "smooth", block: "end" });
  }

  function openSettings() {
    providerInput.value = localStorage.getItem("h27_provider") || "pollinations";
    modelInput.value = localStorage.getItem("h27_model") || modelDefaults[providerInput.value] || modelDefaults.pollinations;
    keyInput.value = localStorage.getItem("h27_api_key") || "";
    modal.hidden = false;
    keyInput.focus();
  }

  function closeSettings() { modal.hidden = true; }

  $("settings-open").addEventListener("click", openSettings);
  $("settings-close").addEventListener("click", closeSettings);
  $("settings-cancel").addEventListener("click", closeSettings);
  modal.addEventListener("click", (event) => { if (event.target === modal) closeSettings(); });
  providerInput.addEventListener("change", () => {
    modelInput.value = modelDefaults[providerInput.value] || "";
  });
  $("settings-save").addEventListener("click", () => {
    localStorage.setItem("h27_provider", providerInput.value);
    localStorage.setItem("h27_model", modelInput.value.trim() || modelDefaults[providerInput.value]);
    if (keyInput.value.trim()) localStorage.setItem("h27_api_key", keyInput.value.trim());
    else localStorage.removeItem("h27_api_key");
    closeSettings();
    setStatus(keyInput.value.trim() ? "Motor configurado" : "Falta motor LLM", keyInput.value.trim() ? "active" : "error");
  });

  async function checkHealth() {
    setStatus("H27 está despertando...", "");
    try {
      const response = await fetch(API_BASE + "/health", { cache: "no-store", signal: AbortSignal.timeout(70000) });
      if (!response.ok) throw new Error("HTTP " + response.status);
      const data = await response.json();
      const hasKey = Boolean(localStorage.getItem("h27_api_key"));
      setStatus(hasKey || data.llm_server_configured ? "H27 activa" : "H27 activa · falta motor LLM", hasKey || data.llm_server_configured ? "active" : "error");
    } catch (_) {
      setStatus("H27 está despertando...", "");
    }
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = messageInput.value.trim();
    if (!message || sendButton.disabled) return;

    appendMessage("user", message);
    history.push({ role: "user", content: message });
    saveHistory();
    messageInput.value = "";
    messageInput.style.height = "auto";
    sendButton.disabled = true;
    pending.hidden = false;
    setStatus("H27 está despertando...", "");
    const timer = setTimeout(() => { pending.hidden = false; }, 900);

    const provider = localStorage.getItem("h27_provider") || "pollinations";
    const model = localStorage.getItem("h27_model") || modelDefaults[provider];
    const apiKey = localStorage.getItem("h27_api_key") || "";

    try {
      const response = await fetch(API_BASE + "/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message,
          history: history.slice(-9, -1),
          provider,
          model,
          api_key: apiKey
        }),
        signal: AbortSignal.timeout(110000)
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || "No se pudo completar la consulta (HTTP " + response.status + ").");
      const answer = data.answer || "H27 recibió una respuesta vacía del servidor.";
      const perspective = Boolean(data.has_perspective);
      appendMessage("assistant", answer, data.sources || [], data.confidence === "declared_by_model" ? "" : (data.confidence || ""), perspective);
      history.push({ role: "assistant", content: answer });
      saveHistory();
      if (data.status === "llm_not_configured") {
        setStatus("Falta motor LLM", "error");
      } else {
        setStatus("H27 activa", "active");
      }
    } catch (error) {
      const messageText = "No pude completar la consulta. " + (error && error.message ? error.message : "Error de conexión.") + "\n\nNo asumiré que la búsqueda o el análisis se realizaron.";
      appendMessage("assistant", messageText, [], "no disponible", false);
      history.push({ role: "assistant", content: messageText });
      saveHistory();
      setStatus("Conexión interrumpida", "error");
    } finally {
      clearTimeout(timer);
      pending.hidden = true;
      sendButton.disabled = false;
      messageInput.focus();
    }
  });

  messageInput.addEventListener("input", () => {
    messageInput.style.height = "auto";
    messageInput.style.height = Math.min(messageInput.scrollHeight, 160) + "px";
  });
  messageInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  history.slice(-30).forEach((item) => appendMessage(item.role, item.content, [], "", false));
  checkHealth();
})();
