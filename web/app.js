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
  const testButton = $("settings-test");
  const testStatus = $("test-status");

  let history = [];
  try { history = JSON.parse(localStorage.getItem("h27_history") || "[]"); } catch (_) { history = []; }

  const modelDefaults = {
    groq: "openai/gpt-oss-120b",
    openrouter: "meta-llama/llama-3.3-70b-instruct:free",
    gemini: "gemini-3.8-flash"
  };
  const signupUrls = {
    groq: "https://console.groq.com/keys",
    openrouter: "https://openrouter.ai/settings/keys",
    gemini: "https://aistudio.google.com/apikey"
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
      const details = document.createElement("details");
      details.className = "sources-disclosure";
      const summary = document.createElement("summary");
      summary.textContent = "Ver fuentes consultadas (" + sources.length + ")";
      details.appendChild(summary);
      const sourceBox = document.createElement("div");
      sourceBox.className = "sources";
      sources.forEach((source, index) => {
        try {
          const parsed = new URL(source.url);
          if (!["https:", "http:"].includes(parsed.protocol)) return;
          const link = document.createElement("a");
          link.className = "source-link";
          link.href = parsed.href;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          link.textContent = (index + 1) + ". " + (source.title || parsed.hostname);
          const detail = document.createElement("span");
          detail.textContent = source.description || parsed.hostname;
          link.appendChild(detail);
          sourceBox.appendChild(link);
        } catch (_) {}
      });
      details.appendChild(sourceBox);
      item.appendChild(details);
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

  function currentSettings() {
    const storedProvider = localStorage.getItem("h27_provider") || "groq";
    const provider = Object.prototype.hasOwnProperty.call(modelDefaults, storedProvider) ? storedProvider : "groq";
    let model = localStorage.getItem("h27_model") || modelDefaults[provider];
    const retiredModels = {
      "llama-3.3-70b-versatile": "openai/gpt-oss-120b",
      "llama-3.1-8b-instant": "openai/gpt-oss-20b",
      "gemini-2.0-flash": "gemini-3.8-flash"
    };
    if (retiredModels[model]) model = retiredModels[model];
    if (provider !== storedProvider || !localStorage.getItem("h27_model")) {
      localStorage.setItem("h27_provider", provider);
      localStorage.setItem("h27_model", model);
    }
    return { provider, model };
  }

  function openSettings() {
    const saved = currentSettings();
    providerInput.value = saved.provider;
    modelInput.value = saved.model;
    keyInput.value = localStorage.getItem("h27_api_key") || "";
    updateKeyHint();
    testStatus.textContent = "";
    modal.hidden = false;
    keyInput.focus();
  }

  function closeSettings() { modal.hidden = true; }
  function updateKeyHint() {
    keyInput.placeholder = "Clave gratuita: " + signupUrls[providerInput.value];
  }
  function persistSettings() {
    localStorage.setItem("h27_provider", providerInput.value);
    localStorage.setItem("h27_model", modelInput.value.trim() || modelDefaults[providerInput.value]);
    if (keyInput.value.trim()) localStorage.setItem("h27_api_key", keyInput.value.trim());
    else localStorage.removeItem("h27_api_key");
  }

  $("settings-open").addEventListener("click", openSettings);
  $("settings-close").addEventListener("click", closeSettings);
  $("settings-cancel").addEventListener("click", closeSettings);
  modal.addEventListener("click", (event) => { if (event.target === modal) closeSettings(); });
  providerInput.addEventListener("change", () => {
    modelInput.value = modelDefaults[providerInput.value];
    updateKeyHint();
    testStatus.textContent = "";
  });
  $("settings-save").addEventListener("click", () => {
    persistSettings();
    closeSettings();
    setStatus(localStorage.getItem("h27_api_key") ? "Motor configurado" : "Falta motor LLM", localStorage.getItem("h27_api_key") ? "active" : "error");
  });

  testButton.addEventListener("click", async () => {
    const apiKey = keyInput.value.trim();
    if (!apiKey) {
      testStatus.textContent = "Pega primero una clave API.";
      testStatus.className = "test-status error";
      return;
    }
    testButton.disabled = true;
    testStatus.textContent = "Probando conexión...";
    testStatus.className = "test-status";
    try {
      const response = await fetch(API_BASE + "/test-llm", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          provider: providerInput.value,
          model: modelInput.value.trim() || modelDefaults[providerInput.value],
          api_key: apiKey
        }),
        signal: AbortSignal.timeout(50000)
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || "Error HTTP " + response.status);
      testStatus.textContent = "Conexión correcta: " + data.provider + " / " + data.model;
      testStatus.className = "test-status success";
    } catch (error) {
      testStatus.textContent = error.message || "No se pudo verificar la clave.";
      testStatus.className = "test-status error";
    } finally {
      testButton.disabled = false;
    }
  });

  async function checkHealth() {
    setStatus("H27 está despertando...", "");
    try {
      const response = await fetch(API_BASE + "/health", { cache: "no-store", signal: AbortSignal.timeout(70000) });
      if (!response.ok) throw new Error("HTTP " + response.status);
      const data = await response.json();
      const hasKey = Boolean(localStorage.getItem("h27_api_key"));
      setStatus(hasKey || data.llm_server_configured ? "H27 activa" : "H27 activa · configura Groq", hasKey || data.llm_server_configured ? "active" : "error");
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

    const saved = currentSettings();
    const provider = saved.provider;
    const model = saved.model;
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
      appendMessage("assistant", answer, data.sources || [], data.confidence === "declared_by_model" ? "" : (data.confidence || ""), Boolean(data.has_perspective));
      history.push({ role: "assistant", content: answer });
      saveHistory();
      if (data.status === "llm_not_configured") setStatus("Configura Groq en ajustes", "error");
      else setStatus("H27 activa", "active");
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
