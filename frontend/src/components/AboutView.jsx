import {
  Bot,
  Lock,
  MapPin,
  PlugZap,
  ShieldCheck,
  Sparkles,
  Truck,
} from "lucide-react";
import { Link } from "react-router-dom";

const STEPS = [
  {
    icon: ShieldCheck,
    title: "1. Save diet & allergens once",
    text: "Pick Veg, Jain, Eggetarian, or Non-veg and block allergens like peanuts, dairy, or shellfish directly in PostgreSQL.",
  },
  {
    icon: Bot,
    title: "2. Order via Genie or MCP",
    text: "Chat naturally with Groq-powered Genie AI — or connect external assistants like Claude, ChatGPT, or Gemini to our authenticated /mcp server.",
  },
  {
    icon: Lock,
    title: "3. Preview & explicit confirmation",
    text: "Orders never place automatically. Every checkout requires an expiring, single-use confirmation token (and extra confirmation above ₹2,000).",
  },
  {
    icon: Truck,
    title: "4. Real ETA & live tracking",
    text: "Delivery time is computed from Haversine distance + dish prep time, with live SSE status updates pushed straight into Genie chat.",
  },
];

const STACK = [
  "React 19",
  "Vite",
  "FastAPI",
  "PostgreSQL",
  "SQLAlchemy",
  "Streamable HTTP MCP",
  "Groq AI",
  "Leaflet + OpenStreetMap",
  "Google OAuth 2.0",
];

export default function AboutView() {
  return (
    <section className="page-section about-page">
      <div className="about-hero">
        <span className="hero-eyebrow">
          <Sparkles size={13} /> ABOUT TWIGGY GENIE
        </span>
        <h2>Safe, AI-native food ordering — built with real guardrails.</h2>
        <p>
          Twiggy Genie lets you discover kitchens, build carts, preview real delivery ETAs, and track live orders through natural language or any MCP-compatible assistant — without ever letting an LLM bypass dietary or checkout safety rules.
        </p>
        <div className="hero-actions">
          <Link className="hero-primary-btn" to="/genie">
            <Sparkles size={15} /> Try Genie AI
          </Link>
          <Link className="hero-secondary-btn dark" to="/restaurants">
            Explore nearby kitchens
          </Link>
        </div>
      </div>

      <div className="about-grid">
        {STEPS.map((step) => {
          const Icon = step.icon;
          return (
            <article key={step.title} className="about-card">
              <div className="about-icon">
                <Icon size={20} />
              </div>
              <h3>{step.title}</h3>
              <p>{step.text}</p>
            </article>
          );
        })}
      </div>

      <div className="about-two-col">
        <article className="about-panel">
          <h3>
            <ShieldCheck size={17} /> Safety by architecture
          </h3>
          <ul>
            <li>Dietary &amp; allergen rules are enforced in backend SQL and cart/order code — never prompt-only.</li>
            <li>Orders above <strong>₹2,000</strong> require extra explicit confirmation.</li>
            <li>Adversarial instructions hidden in restaurant descriptions are isolated as untrusted data.</li>
            <li>Closed restaurants and cross-user order access are strictly blocked.</li>
            <li>Delivery location (Leaflet map) and live device GPS can be set independently.</li>
          </ul>
        </article>

        <article className="about-panel">
          <h3>
            <PlugZap size={17} /> Remote MCP Server
          </h3>
          <p className="about-muted">
            External assistants connect to Twiggy Genie using Streamable HTTP with per-user Bearer JWT authentication:
          </p>
          <div className="about-code-box">
            <span>Endpoint</span>
            <code>/mcp</code>
          </div>
          <p className="about-muted">
            Core tools: <code>search_restaurants</code>, <code>get_menu</code>, <code>add_to_cart</code>, <code>view_cart</code>, <code>preview_order</code>, <code>place_order</code>, <code>track_order</code>, <code>cancel_order</code>.
          </p>
          <div className="about-location-note">
            <MapPin size={14} /> 120 kitchens · 3,000 dishes · 6 Indian cities (Bengaluru, Chennai, Delhi, Hyderabad, Mumbai, Pune).
          </div>
        </article>
      </div>

      <div className="about-stack">
        <span className="eyebrow">BUILT WITH</span>
        <div className="stack-chips">
          {STACK.map((item) => (
            <span key={item} className="stack-chip">
              {item}
            </span>
          ))}
        </div>
      </div>
    </section>
  );
}
