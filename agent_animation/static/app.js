const ROOM_IDS = ["management", "work", "rest"];
const POLL_INTERVAL_MS = 2000;
const cards = new Map();

async function fetchState() {
  const response = await fetch("/api/state", { cache: "no-store" });
  if (!response.ok) {
    let message = `State request failed with status ${response.status}`;
    try {
      const body = await response.json();
      if (body.error) {
        message = body.error;
      }
    } catch (_error) {
      // Keep the status-based message when the response is not JSON.
    }
    throw new Error(message);
  }
  return response.json();
}

function createCard(agent) {
  const card = document.createElement("article");
  card.className = "agent-card";
  card.dataset.agentId = agent.id;

  const avatar = document.createElement("div");
  avatar.className = "agent-avatar";
  avatar.textContent = agent.name.slice(0, 1).toUpperCase();

  const name = document.createElement("div");
  name.className = "agent-name";
  name.textContent = agent.name;
  name.title = agent.name;

  const status = document.createElement("div");
  status.className = "agent-status";

  card.append(avatar, name, status);

  const badge = document.createElement("span");
  badge.className = agent.is_main
    ? "agent-main-badge"
    : "agent-subagent-badge";
  badge.textContent = agent.is_main ? "Main" : "Subagent";
  card.append(badge);

  return card;
}

function updateCard(card, agent) {
  card.classList.toggle("is-working", agent.status === "working");
  card.classList.toggle("is-idle", agent.status === "idle");
  card.dataset.status = agent.status;
  card.querySelector(".agent-status").textContent =
    agent.status === "working" ? "Working" : "Idle";
}

function renderState(state) {
  const presentKeys = new Set();

  for (const roomId of ROOM_IDS) {
    const container = document.getElementById(`room-${roomId}`);
    const roomAgents = (state.agents || []).filter((agent) =>
      (agent.rooms || []).includes(roomId)
    );

    for (const agent of roomAgents) {
      const key = `${roomId}:${agent.id}`;
      presentKeys.add(key);
      let card = cards.get(key);
      if (!card) {
        card = createCard(agent);
        cards.set(key, card);
        container.append(card);
      }
      updateCard(card, agent);
    }
  }

  for (const [key, card] of cards) {
    if (!presentKeys.has(key)) {
      card.remove();
      cards.delete(key);
    }
  }
}

function setConnectionStatus(message, kind) {
  const element = document.getElementById("connection-status");
  element.textContent = message;
  element.classList.toggle("connected", kind === "connected");
  element.classList.toggle("error", kind === "error");
}

async function refresh() {
  try {
    const state = await fetchState();
    renderState(state);
    setConnectionStatus("Connected", "connected");
  } catch (error) {
    console.error(error);
    setConnectionStatus(error.message || "Connection error", "error");
  }
}

refresh();
setInterval(refresh, POLL_INTERVAL_MS);
