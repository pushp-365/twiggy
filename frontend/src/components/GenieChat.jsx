import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Send,
  Sparkles,
  Wrench,
  CheckCircle2,
  AlertTriangle,
  RotateCcw,
  Star,
  Clock,
  ChevronDown,
  ChevronUp,
} from "lucide-react";
import { API_BASE_URL, getAuthToken } from "../services/api";
import { getDishImage } from "../utils/foodImages";

const SUGGESTIONS = [
  "Find something spicy under ₹300 that arrives in 30 minutes",
  "Recommend a light meal matching my diet",
  "Show my cart",
  "Track my latest order",
];

// Lightweight, XSS-safe inline Markdown renderer (bold, italic, inline code).
function renderInline(text, keyPrefix = "i") {
  const parts = String(text || "").split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
  return parts.map((part, idx) => {
    const key = `${keyPrefix}-${idx}`;
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={key}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code key={key} className="md-code">
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      return <em key={key}>{part.slice(1, -1)}</em>;
    }
    return <span key={key}>{part}</span>;
  });
}

function isTableDivider(line) {
  return /^\s*\|?(\s*:?-+:?\s*\|)+\s*:?-+:?\s*\|?\s*$/.test(line);
}

function splitTableRow(line) {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

// XSS-safe Markdown block renderer supporting tables, bullet/numbered lists, headings, and paragraphs.
function FormattedMessage({ content }) {
  const lines = String(content || "").split(/\r?\n/);
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // Markdown table
    if (
      trimmed.includes("|") &&
      i + 1 < lines.length &&
      isTableDivider(lines[i + 1])
    ) {
      const headers = splitTableRow(trimmed);
      const rows = [];
      i += 2;
      while (i < lines.length && lines[i].trim().includes("|")) {
        rows.push(splitTableRow(lines[i]));
        i += 1;
      }
      blocks.push(
        <div className="md-table-wrap" key={`tbl-${i}`}>
          <table className="md-table">
            <thead>
              <tr>
                {headers.map((h, hi) => (
                  <th key={hi}>{renderInline(h, `th-${i}-${hi}`)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, ri) => (
                <tr key={ri}>
                  {headers.map((_, ci) => (
                    <td key={ci}>{renderInline(row[ci] ?? "", `td-${i}-${ri}-${ci}`)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // Heading
    const headingMatch = trimmed.match(/^#{1,3}\s+(.+)$/);
    if (headingMatch) {
      blocks.push(
        <h4 className="md-heading" key={`h-${i}`}>
          {renderInline(headingMatch[1], `ht-${i}`)}
        </h4>
      );
      i += 1;
      continue;
    }

    // Bullet list
    if (/^[-*•]\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*•]\s+/, ""));
        i += 1;
      }
      blocks.push(
        <ul className="md-list" key={`ul-${i}`}>
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item, `uli-${i}-${idx}`)}</li>
          ))}
        </ul>
      );
      continue;
    }

    // Numbered list
    if (/^\d+\.\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, ""));
        i += 1;
      }
      blocks.push(
        <ol className="md-list ordered" key={`ol-${i}`}>
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item, `oli-${i}-${idx}`)}</li>
          ))}
        </ol>
      );
      continue;
    }

    // Regular paragraph (group contiguous plain lines)
    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^[-*•]\s+/.test(lines[i].trim()) &&
      !/^\d+\.\s+/.test(lines[i].trim()) &&
      !/^#{1,3}\s+/.test(lines[i].trim()) &&
      !(lines[i].trim().includes("|") && i + 1 < lines.length && isTableDivider(lines[i + 1]))
    ) {
      paraLines.push(lines[i].trim());
      i += 1;
    }
    blocks.push(
      <p className="md-para" key={`p-${i}`}>
        {renderInline(paraLines.join(" "), `pt-${i}`)}
      </p>
    );
  }

  return <div className="md-body">{blocks}</div>;
}

function ToolTraceList({ traces, activeTool }) {
  const [expanded, setExpanded] = useState(false);
  if ((!traces || traces.length === 0) && !activeTool) return null;

  return (
    <div className="tool-trace-box">
      <button
        type="button"
        className="tool-trace-toggle"
        onClick={() => setExpanded((v) => !v)}
      >
        <span>
          <Wrench size={13} />{" "}
          {activeTool
            ? activeTool.label
            : `${traces.length} tool step${traces.length === 1 ? "" : "s"} completed`}
        </span>
        {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
      </button>

      {(expanded || activeTool) && (
        <ul className="tool-trace-list">
          {traces?.map((trace, idx) => (
            <li key={`${trace.tool}-${idx}`} className={trace.ok ? "ok" : "err"}>
              {trace.ok ? <CheckCircle2 size={13} /> : <AlertTriangle size={13} />}
              <div>
                <strong>{trace.label}</strong>
                <span className="tool-name-chip">{trace.tool}</span>
                <small>{trace.summary}</small>
              </div>
            </li>
          ))}
          {activeTool && (
            <li className="running">
              <span className="pulse-dot" />
              <div>
                <strong>{activeTool.label}</strong>
                <span className="tool-name-chip">{activeTool.tool}</span>
              </div>
            </li>
          )}
        </ul>
      )}
    </div>
  );
}

function chatStorageKey(userId) {
  return userId ? `twiggy_genie_chat_${userId}` : null;
}

function buildWelcomeMessage(profile) {
  return {
    role: "assistant",
    content: `Hi${profile?.name ? ` ${profile.name.split(" ")[0]}` : ""}! I'm Twiggy Genie. I can search safe restaurants in ${profile?.city || "your city"}, check menus, manage your cart, preview orders with real delivery ETA, and track your deliveries live right here. What are you craving?`,
    traces: [],
    recommendations: [],
    preview: null,
  };
}

function loadSavedChat(userId, profile) {
  const key = chatStorageKey(userId);
  if (key) {
    try {
      const raw = window.localStorage.getItem(key);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed?.messages) && parsed.messages.length > 0) {
          return {
            messages: parsed.messages.slice(-60),
            history: Array.isArray(parsed.history) ? parsed.history.slice(-12) : [],
            genieState: parsed.genieState || null,
          };
        }
      }
    } catch {
      // Ignore corrupt storage and start fresh.
    }
  }
  return {
    messages: [buildWelcomeMessage(profile)],
    history: [],
    genieState: null,
  };
}

export default function GenieChat({
  profile,
  activeOrderId,
  onCartChange,
  onOrderPlaced,
  onOrderUpdate,
  onAddDish,
  busyDish,
}) {
  const initialChat = loadSavedChat(profile?.id, profile);
  const [messages, setMessages] = useState(initialChat.messages);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [statusText, setStatusText] = useState("");
  const [activeTool, setActiveTool] = useState(null);
  const [liveTraces, setLiveTraces] = useState([]);
  const [streamingText, setStreamingText] = useState("");
  const [genieState, setGenieState] = useState(initialChat.genieState);
  const [history, setHistory] = useState(initialChat.history);
  const [error, setError] = useState("");
  const [usualPrompt, setUsualPrompt] = useState(null);
  const [trackedOrderId, setTrackedOrderId] = useState(activeOrderId || null);
  const loadedUserIdRef = useRef(profile?.id || null);
  const chatWindowRef = useRef(null);

  // Restore saved chat once profile loads (or if user switches accounts).
  useEffect(() => {
    if (!profile?.id || loadedUserIdRef.current === profile.id) return;
    loadedUserIdRef.current = profile.id;
    const saved = loadSavedChat(profile.id, profile);
    setMessages(saved.messages);
    setHistory(saved.history);
    setGenieState(saved.genieState);
  }, [profile]);

  // Persist chat per user whenever messages/history/state change.
  useEffect(() => {
    const key = chatStorageKey(profile?.id);
    if (!key) return;
    try {
      window.localStorage.setItem(
        key,
        JSON.stringify({
          messages: messages.slice(-60),
          history: history.slice(-12),
          genieState,
        })
      );
    } catch {
      // Ignore storage quota errors cleanly.
    }
  }, [profile?.id, messages, history, genieState]);

  // Sync active order ID placed outside chat
  useEffect(() => {
    if (activeOrderId && activeOrderId !== trackedOrderId) {
      setTrackedOrderId(activeOrderId);
    }
  }, [activeOrderId, trackedOrderId]);

  // G2: Fetch safe preference memory ("your usual?") on mount
  useEffect(() => {
    const token = getAuthToken();
    if (!token) return;
    let cancelled = false;
    fetch(`${API_BASE_URL}/genie/memory`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!cancelled && data?.has_history && data.usual_suggestion) {
          setUsualPrompt(data.usual_suggestion);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [profile?.id, profile?.diet, profile?.allergens]);

  // G3: Push live order status updates directly into the Genie chat via SSE
  useEffect(() => {
    if (!trackedOrderId) return;
    const token = getAuthToken();
    if (!token) return;

    const controller = new AbortController();
    let seenInitial = false;

    const connect = async () => {
      try {
        const resp = await fetch(`${API_BASE_URL}/orders/${trackedOrderId}/stream`, {
          headers: { Authorization: `Bearer ${token}` },
          signal: controller.signal,
        });
        if (!resp.ok || !resp.body) return;
        const reader = resp.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buf = "";

        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += decoder.decode(value, { stream: true });
          const frames = buf.split("\n\n");
          buf = frames.pop() || "";

          for (const frame of frames) {
            const line = frame.trim();
            if (!line.startsWith("data:")) continue;
            let ev;
            try {
              ev = JSON.parse(line.slice(5).trim());
            } catch {
              continue;
            }
            if (ev.type !== "order_update") continue;
            onOrderUpdate?.(ev.order);

            // Push status transition cards directly into chat (skip duplicate initial state)
            if (!seenInitial) {
              seenInitial = true;
              continue;
            }
            setMessages((prev) => [
              ...prev,
              {
                role: "assistant",
                content: `**Live update — Order #${ev.order_id}:** ${ev.message}`,
                order: ev.order,
                isLiveUpdate: true,
              },
            ]);
            if (ev.status === "DELIVERED" || ev.status === "CANCELLED") {
              setTrackedOrderId(null);
              return;
            }
          }
        }
      } catch {
        // Stream aborted on unmount/order switch — safe to ignore.
      }
    };

    connect();
    return () => controller.abort();
  }, [trackedOrderId, onOrderUpdate]);

  useEffect(() => {
    const el = chatWindowRef.current;
    if (el) {
      el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
    }
  }, [messages, streamingText, liveTraces, activeTool]);

  const sendMessage = async (rawText) => {
    const text = (rawText ?? input).trim();
    if (!text || busy) return;

    setInput("");
    setError("");
    setBusy(true);
    setStatusText("Connecting to Genie...");
    setActiveTool(null);
    setLiveTraces([]);
    setStreamingText("");

    setMessages((prev) => [...prev, { role: "user", content: text }]);

    try {
      const token = getAuthToken();
      const response = await fetch(`${API_BASE_URL}/genie/chat/stream`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({
          message: text,
          state: genieState,
          history,
        }),
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        throw new Error(errData.detail || `Request failed (${response.status})`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";
      let collectedText = "";
      const collectedTraces = [];

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split("\n\n");
        buffer = lines.pop() || "";

        for (const chunk of lines) {
          const line = chunk.trim();
          if (!line.startsWith("data:")) continue;
          const payloadStr = line.slice(5).trim();
          if (!payloadStr) continue;

          let event;
          try {
            event = JSON.parse(payloadStr);
          } catch {
            continue;
          }

          if (event.type === "status") {
            setStatusText(event.text);
          } else if (event.type === "tool_start") {
            setActiveTool({ tool: event.tool, label: event.label });
            setStatusText(event.label);
          } else if (event.type === "tool_result") {
            setActiveTool(null);
            collectedTraces.push({
              tool: event.tool,
              label: event.label,
              args: event.args,
              summary: event.summary,
              ok: event.ok,
              error: event.error,
            });
            setLiveTraces([...collectedTraces]);
          } else if (event.type === "delta") {
            collectedText += event.text;
            setStreamingText(collectedText);
          } else if (event.type === "error") {
            throw new Error(event.detail || "Genie encountered an error.");
          } else if (event.type === "done") {
            setGenieState(event.state || null);
            setHistory(event.history || []);
            if (event.cart) onCartChange?.(event.cart);
            if (event.order) {
              onOrderPlaced?.(event.order);
              if (event.order.order_id) {
                setTrackedOrderId(event.order.order_id);
              }
            }

            setMessages((prev) => [
              ...prev,
              {
                role: "assistant",
                content: event.message || collectedText,
                traces: event.tool_traces || collectedTraces,
                recommendations: event.recommendations || [],
                preview: event.preview || null,
                order: event.order || null,
              },
            ]);
            setStreamingText("");
            setLiveTraces([]);
            setActiveTool(null);
            setStatusText("");
          }
        }
      }
    } catch (err) {
      setError(err.message || "Could not reach Genie AI.");
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `Sorry, I ran into an issue: ${err.message || "Please try again."}`,
          traces: liveTraces,
          isError: true,
        },
      ]);
      setStreamingText("");
      setActiveTool(null);
      setLiveTraces([]);
      setStatusText("");
    } finally {
      setBusy(false);
    }
  };

  const resetChat = () => {
    const key = chatStorageKey(profile?.id);
    if (key) {
      window.localStorage.removeItem(key);
    }
    setMessages([
      {
        role: "assistant",
        content: "Started a fresh conversation! What would you like to order today?",
        traces: [],
        recommendations: [],
        preview: null,
      },
    ]);
    setGenieState(null);
    setHistory([]);
    setError("");
  };

  return (
    <section className="genie-page">
      <div className="genie-top-bar">
        <div>
          <span className="eyebrow">AI FOOD ASSISTANT</span>
          <h2>Genie AI</h2>
        </div>
        <button type="button" className="secondary-button" onClick={resetChat} disabled={busy}>
          <RotateCcw size={14} /> New chat
        </button>
      </div>

      <div className="genie-suggestions">
        {usualPrompt && (
          <button
            key={usualPrompt}
            type="button"
            className="suggestion-chip usual-chip"
            disabled={busy}
            onClick={() => sendMessage(usualPrompt)}
          >
            <Sparkles size={12} /> {usualPrompt}
          </button>
        )}
        {SUGGESTIONS.map((prompt) => (
          <button
            key={prompt}
            type="button"
            className="suggestion-chip"
            disabled={busy}
            onClick={() => sendMessage(prompt)}
          >
            <Sparkles size={12} /> {prompt}
          </button>
        ))}
      </div>

      <div className="genie-chat-window" ref={chatWindowRef}>
        {messages.map((msg, idx) => (
          <div key={idx} className={`chat-bubble-row ${msg.role}`}>
            <div className={`chat-bubble ${msg.role} ${msg.isError ? "error" : ""}`}>
              {msg.role === "assistant" && msg.traces?.length > 0 && (
                <ToolTraceList traces={msg.traces} />
              )}
              {msg.role === "assistant" ? (
                <FormattedMessage content={msg.content} />
              ) : (
                <div className="chat-text">{msg.content}</div>
              )}

              {msg.preview && (
                <div className="genie-preview-card">
                  <div className="preview-card-head">
                    <strong>Order Preview · {msg.preview.restaurant_name}</strong>
                    {msg.preview.high_value_confirmation_required && (
                      <span className="hv-badge">
                        <AlertTriangle size={12} /> Above ₹2,000
                      </span>
                    )}
                  </div>
                  <ul>
                    {msg.preview.items.map((item) => (
                      <li key={item.dish_id}>
                        <span>{item.quantity}× {item.dish_name}</span>
                        <strong>₹{item.subtotal}</strong>
                      </li>
                    ))}
                  </ul>
                  <div className="preview-card-meta">
                    <span>Total: <strong>₹{msg.preview.subtotal}</strong></span>
                    <span>
                      <Clock size={12} />{" "}
                      {msg.preview.estimated_delivery_minutes != null
                        ? `${msg.preview.estimated_delivery_minutes} min ETA`
                        : "ETA unavailable"}
                    </span>
                  </div>
                  <p className="muted">{msg.preview.delivery_address}</p>
                  {genieState?.confirmation_id === msg.preview.confirmation_id && (
                    <button
                      type="button"
                      className="checkout-button"
                      disabled={busy}
                      onClick={() => sendMessage("Yes, confirm and place the order")}
                    >
                      {msg.preview.high_value_confirmation_required && !genieState?.high_value_confirmed
                        ? "Confirm high-value order"
                        : "Yes, place order"}
                    </button>
                  )}
                </div>
              )}

              {msg.order && (
                <div className="genie-order-card">
                  <CheckCircle2 size={16} />
                  <span>
                    Order <strong>#{msg.order.order_id}</strong> placed · ₹{msg.order.total_amount} ·{" "}
                    <em>{msg.order.status}</em>
                  </span>
                  <Link to="/orders" className="genie-order-link">
                    View in My Orders →
                  </Link>
                </div>
              )}

              {msg.recommendations?.length > 0 && (
                <div className="genie-rec-grid">
                  {msg.recommendations.slice(0, 4).map((dish) => (
                    <div key={dish.dish_id} className="genie-rec-item">
                      <img
                        src={getDishImage(dish.dish_name, dish.restaurant?.cuisine)}
                        alt={dish.dish_name}
                        className="genie-rec-thumb"
                        loading="lazy"
                      />
                      <div className="genie-rec-copy">
                        <strong>{dish.dish_name}</strong>
                        <small>
                          {dish.restaurant?.name} · <Star size={11} fill="currentColor" /> {dish.rating ?? "New"} · Spice {dish.spice_level}/5
                        </small>
                        <span className="genie-rec-price">
                          ₹{dish.price}
                          {dish.delivery_eta?.estimated_delivery_minutes != null &&
                            ` · ${dish.delivery_eta.estimated_delivery_minutes} min`}
                        </span>
                      </div>
                      <button
                        type="button"
                        disabled={busyDish === dish.dish_id}
                        onClick={() => onAddDish?.({ id: dish.dish_id, name: dish.dish_name })}
                      >
                        {busyDish === dish.dish_id ? "Adding…" : "Add +"}
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))}

        {busy && (
          <div className="chat-bubble-row assistant">
            <div className="chat-bubble assistant">
              <ToolTraceList traces={liveTraces} activeTool={activeTool} />
              {streamingText ? (
                <FormattedMessage content={streamingText} />
              ) : (
                <div className="chat-thinking">
                  <span className="pulse-dot" /> {statusText || "Thinking..."}
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {error && <div className="notice error-notice">{error}</div>}

      <form
        className="genie-form"
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage(input);
        }}
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Try 'spicy veg under ₹300 in 30 min' or 'make it two'"
          disabled={busy}
        />
        <button type="submit" className="checkout-button" disabled={busy || !input.trim()}>
          <Send size={16} /> {busy ? "Working…" : "Send"}
        </button>
      </form>
    </section>
  );
}
