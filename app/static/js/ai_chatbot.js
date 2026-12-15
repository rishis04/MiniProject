document.addEventListener("DOMContentLoaded", () => {
  const root = document.getElementById("ai-chatbot-root");
  if (!root) return;

  const fab = document.getElementById("ai-chatbot-fab");
  const win = document.getElementById("ai-chatbot-window");
  const expandBtn = document.getElementById("ai-expand-btn");
  const closeBtn = document.getElementById("ai-close-btn");
  const newChatBtn = document.getElementById("ai-new-chat-btn");
  const messagesEl = document.getElementById("ai-chat-messages");
  const form = document.getElementById("ai-chat-form");
  const input = document.getElementById("ai-chat-input");
  const sendBtn = document.getElementById("ai-chat-send");
  const typingEl = document.getElementById("ai-typing-indicator");
  const statusBadge = document.getElementById("ai-status-badge");
  const statusText = document.getElementById("ai-status-text");
  const promptsEl = document.getElementById("ai-suggested-prompts");

  const WELCOME_MESSAGE =
    "Hello! I'm your AI Blood Donation Assistant. I can help you find potential donors, create blood requests, check request status and manage your activities. What can I help you with today?";

  let conversationId = null;
  let historyLoaded = false;
  let isBusy = false;

  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  function setStatus(ready) {
    statusBadge.classList.remove("ai-status-checking", "ai-status-ready", "ai-status-offline");
    if (ready) {
      statusBadge.classList.add("ai-status-ready");
      statusText.textContent = "Ready";
    } else {
      statusBadge.classList.add("ai-status-offline");
      statusText.textContent = "LLM not configured";
    }
  }

  function scrollToBottom() {
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function appendMessageBubble(role, text) {
    const div = document.createElement("div");
    div.className = `ai-msg ${role === "user" ? "ai-msg-user" : "ai-msg-assistant"}`;
    div.textContent = text;
    messagesEl.appendChild(div);
    scrollToBottom();
  }

  function appendApprovalCard(pendingAction) {
    if (!pendingAction || !pendingAction.action_id) return;
    const summary = pendingAction.summary || {};

    const card = document.createElement("div");
    card.className = "ai-card ai-card-approval";
    card.dataset.actionId = pendingAction.action_id;

    const title = document.createElement("div");
    title.className = "ai-card-title";
    title.textContent = summary.title || "CONFIRM ACTION";
    card.appendChild(title);

    (summary.fields || []).forEach((field) => {
      const row = document.createElement("div");
      row.className = "ai-card-row";
      const lbl = document.createElement("span");
      lbl.className = "ai-card-label";
      lbl.textContent = field.label;
      const val = document.createElement("span");
      val.textContent = field.value;
      row.appendChild(lbl);
      row.appendChild(val);
      card.appendChild(row);
    });

    if (summary.donors && summary.donors.length) {
      const list = document.createElement("div");
      list.style.marginTop = "0.4rem";
      list.textContent =
        "Selected donors: " +
        summary.donors.map((d) => `${d.display_name} (${d.blood_group}, ${d.city})`).join(", ");
      card.appendChild(list);
    }

    if (summary.warning) {
      const warn = document.createElement("div");
      warn.className = "ai-card-warning";
      warn.textContent = summary.warning;
      card.appendChild(warn);
    }

    const actions = document.createElement("div");
    actions.className = "ai-card-actions";

    const approveBtn = document.createElement("button");
    approveBtn.type = "button";
    approveBtn.className = "ai-btn-approve";
    approveBtn.textContent = summary.action_label || "Approve";

    const cancelBtn = document.createElement("button");
    cancelBtn.type = "button";
    cancelBtn.className = "ai-btn-cancel";
    cancelBtn.textContent = "Cancel";

    approveBtn.addEventListener("click", () => handleDecision(pendingAction.action_id, true, approveBtn, cancelBtn));
    cancelBtn.addEventListener("click", () => handleDecision(pendingAction.action_id, false, approveBtn, cancelBtn));

    actions.appendChild(approveBtn);
    actions.appendChild(cancelBtn);
    card.appendChild(actions);

    messagesEl.appendChild(card);
    scrollToBottom();
  }

  function appendResultCard(result) {
    if (!result) return;
    const card = document.createElement("div");
    card.className = "ai-card ai-card-result";

    const title = document.createElement("div");
    title.className = "ai-card-title";
    title.textContent = result.title || "OPERATION RESULT";
    card.appendChild(title);

    const rows = [];
    if (result.request_id !== undefined) rows.push(["Request ID", `#${result.request_id}`]);
    if (result.required_blood_group) rows.push(["Blood Group", result.required_blood_group]);
    if (result.city) rows.push(["City", result.city]);
    if (result.status) rows.push(["Status", result.status]);
    if (result.successfully_submitted !== undefined) {
      rows.push(["Successfully submitted", String(result.successfully_submitted)]);
      rows.push(["Failed", String(result.failed_count || 0)]);
    }
    if (result.cancelled_pending_responses !== undefined) {
      rows.push(["Cancelled pending", String(result.cancelled_pending_responses)]);
    }

    rows.forEach(([k, v]) => {
      const row = document.createElement("div");
      row.className = "ai-card-row";
      const lbl = document.createElement("span");
      lbl.className = "ai-card-label";
      lbl.textContent = k;
      const val = document.createElement("span");
      val.textContent = v;
      row.appendChild(lbl);
      row.appendChild(val);
      card.appendChild(row);
    });

    if (result.message) {
      const msg = document.createElement("div");
      msg.style.marginTop = "0.4rem";
      msg.textContent = result.message;
      card.appendChild(msg);
    }

    messagesEl.appendChild(card);
    scrollToBottom();
  }

  async function handleDecision(actionId, approve, approveBtn, cancelBtn) {
    approveBtn.disabled = true;
    cancelBtn.disabled = true;
    typingEl.hidden = false;

    const endpoint = approve ? "/ai/approve" : "/ai/cancel";
    try {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCsrfToken(),
        },
        body: JSON.stringify({ action_id: actionId, conversation_id: conversationId }),
      });
      const data = await res.json();
      if (!res.ok) {
        appendMessageBubble("assistant", data.error || "Unable to process decision.");
        return;
      }
      if (approve && data.result) {
        appendResultCard(data.result);
      } else {
        appendMessageBubble("assistant", data.message || "Action cancelled.");
      }
    } catch (err) {
      appendMessageBubble("assistant", "Network error while processing your decision.");
    } finally {
      typingEl.hidden = true;
    }
  }

  async function loadHistory() {
    messagesEl.innerHTML = "";
    appendMessageBubble("assistant", WELCOME_MESSAGE);
    try {
      const url = conversationId ? `/ai/history?conversation_id=${encodeURIComponent(conversationId)}` : "/ai/history";
      const res = await fetch(url, { headers: { Accept: "application/json" } });
      if (!res.ok) {
        setStatus(false);
        return;
      }
      const data = await res.json();
      setStatus(Boolean(data.ai_ready));
      conversationId = data.conversation_id;

      (data.messages || []).forEach((m) => {
        appendMessageBubble(m.role, m.content);
        if (m.metadata && m.metadata.action_result) {
          appendResultCard(m.metadata.action_result);
        }
      });

      if (data.pending_action) {
        appendApprovalCard(data.pending_action);
      }
      historyLoaded = true;
    } catch (err) {
      setStatus(false);
    }
  }

  async function sendMessage(text) {
    const clean = text.trim();
    if (!clean || isBusy) return;

    isBusy = true;
    sendBtn.disabled = true;
    appendMessageBubble("user", clean);
    input.value = "";
    typingEl.hidden = false;

    try {
      const res = await fetch("/ai/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCsrfToken(),
        },
        body: JSON.stringify({ message: clean, conversation_id: conversationId }),
      });
      const data = await res.json();
      if (!res.ok) {
        appendMessageBubble("assistant", data.error || "Something went wrong.");
        return;
      }
      if (data.conversation_id) {
        conversationId = data.conversation_id;
      }
      if (data.ai_ready !== undefined) {
        setStatus(Boolean(data.ai_ready));
      }
      if (data.reply) {
        appendMessageBubble("assistant", data.reply);
      }
      if (data.pending_action) {
        appendApprovalCard(data.pending_action);
      }
    } catch (err) {
      appendMessageBubble("assistant", "Network error communicating with the assistant.");
    } finally {
      typingEl.hidden = true;
      isBusy = false;
      sendBtn.disabled = false;
      input.focus();
    }
  }

  function toggleWindow(open) {
    win.hidden = !open;
    fab.setAttribute("aria-expanded", String(open));
    if (open) {
      if (!historyLoaded) {
        loadHistory();
      }
      setTimeout(() => input.focus(), 50);
    }
  }

  fab.addEventListener("click", () => toggleWindow(win.hidden));
  closeBtn.addEventListener("click", () => toggleWindow(false));
  if (expandBtn) {
    expandBtn.addEventListener("click", () => {
      const expanded = win.classList.toggle("is-expanded");
      win.style.width = "";
      win.style.height = "";
      expandBtn.setAttribute("aria-pressed", String(expanded));
      expandBtn.title = expanded ? "Restore assistant size" : "Expand assistant";
      expandBtn.setAttribute("aria-label", expandBtn.title);
    });
  }

  newChatBtn.addEventListener("click", async () => {
    try {
      const res = await fetch("/ai/conversations/new", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCsrfToken(),
        },
      });
      if (res.ok) {
        const data = await res.json();
        conversationId = data.conversation_id;
        messagesEl.innerHTML = "";
        appendMessageBubble("assistant", WELCOME_MESSAGE);
      }
    } catch (err) {
      // ignore
    }
  });

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    sendMessage(input.value);
  });

  if (promptsEl) {
    promptsEl.querySelectorAll(".ai-prompt-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        const prompt = chip.getAttribute("data-prompt");
        if (prompt) sendMessage(prompt);
      });
    });
  }
});
