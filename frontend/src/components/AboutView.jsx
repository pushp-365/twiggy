import {
  Clock,
  ExternalLink,
  Globe,
  Heart,
  Mail,
  MapPin,
  ShieldCheck,
  Sparkles,
  Utensils,
} from "lucide-react";
import { Link } from "react-router-dom";

const PROMISES = [
  {
    icon: ShieldCheck,
    title: "Food you can trust",
    text: "Set your dietary preference (Vegetarian, Jain, Eggetarian, or Non-veg) and food allergies once. Every menu, search, and recommendation respects them automatically.",
  },
  {
    icon: Sparkles,
    title: "Effortless ordering with Genie",
    text: "Skip endless scrolling. Simply tell Twiggy Genie what you're craving — spicy, mild, light, or under a budget — and it builds your order in seconds.",
  },
  {
    icon: Clock,
    title: "Honest delivery times",
    text: "Delivery estimates are based on real kitchen preparation time and the actual distance to your chosen drop-off location — no guesswork.",
  },
  {
    icon: Heart,
    title: "Always your call",
    text: "We never place an order behind your back. You always review your full summary, address, and price before confirming — with an extra check on orders above ₹2,000.",
  },
];

const CITIES = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"];

export default function AboutView() {
  return (
    <section className="page-section about-page">
      <div className="about-hero">
        <span className="hero-eyebrow">
          <Utensils size={13} /> ABOUT TWIGGY
        </span>
        <h2>Thoughtful food delivery, built around you.</h2>
        <p>
          Twiggy Genie takes the stress out of deciding what to eat. Whether you follow a Jain diet, avoid specific allergens, have a tight budget, or just want dinner fast, Twiggy keeps every order safe, personal, and effortless.
        </p>
        <div className="hero-actions">
          <Link className="hero-primary-btn" to="/genie">
            <Sparkles size={15} /> Ask Genie what to eat
          </Link>
          <Link className="hero-secondary-btn" to="/restaurants">
            Browse nearby kitchens
          </Link>
        </div>
      </div>

      <div className="about-grid">
        {PROMISES.map((item) => {
          const Icon = item.icon;
          return (
            <article key={item.title} className="about-card">
              <div className="about-icon">
                <Icon size={20} />
              </div>
              <h3>{item.title}</h3>
              <p>{item.text}</p>
            </article>
          );
        })}
      </div>

      <div className="about-two-col">
        <article className="about-panel">
          <h3>
            <MapPin size={17} /> Where we deliver
          </h3>
          <p className="about-muted">
            Choose your live location or pin any delivery spot on the map — home, office, or a friend's place. Currently serving <strong>120+ kitchens</strong> and <strong>3,000+ dishes</strong> across six major Indian cities:
          </p>
          <div className="stack-chips">
            {CITIES.map((city) => (
              <span key={city} className="stack-chip city-chip">
                {city}
              </span>
            ))}
          </div>
        </article>

        <article className="about-panel">
          <h3>
            <ShieldCheck size={17} /> How ordering works
          </h3>
          <ul>
            <li>Pick your diet and allergens once in <strong>Settings</strong>.</li>
            <li>Discover nearby kitchens or chat naturally with <strong>Genie</strong>.</li>
            <li>Review your full order preview, delivery spot, and arrival time.</li>
            <li>Confirm when ready — and follow every step live in <strong>My Orders</strong>.</li>
            <li>Change your mind? Eligible orders can be cancelled right from the app.</li>
          </ul>
        </article>
      </div>

      {/* Professional Creator / Founder Footer Card */}
      <footer className="creator-card">
        <div className="creator-left">
          <div className="creator-monogram" aria-hidden="true">
            PS
          </div>
          <div>
            <span className="creator-eyebrow">DESIGNED &amp; CREATED BY</span>
            <h3>Pushp Sharma</h3>
            <p>
              Thank you for using Twiggy Genie. Have feedback, ideas, or want to collaborate? I'd love to hear from you.
            </p>
          </div>
        </div>

        <div className="creator-links">
          <a
            href="mailto:pushpshar1@gmail.com"
            className="creator-link-btn primary"
          >
            <Mail size={16} />
            <span>pushpshar1@gmail.com</span>
          </a>
          <a
            href="https://www.linkedin.com/in/pushp-sharma-b20488331/"
            target="_blank"
            rel="noopener noreferrer"
            className="creator-link-btn"
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M19 3A2 2 0 0 1 21 5v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.88 8.56a1.68 1.68 0 0 0 1.68-1.68c0-.93-.75-1.69-1.68-1.69a1.69 1.69 0 0 0-1.69 1.69c0 .93.76 1.68 1.69 1.68m1.39 9.94v-8.37H5.5v8.37h2.77z" />
            </svg>
            <span>LinkedIn</span>
            <ExternalLink size={13} />
          </a>
          <a
            href="https://pushpportfolio.vercel.app/"
            target="_blank"
            rel="noopener noreferrer"
            className="creator-link-btn"
          >
            <Globe size={16} />
            <span>Portfolio</span>
            <ExternalLink size={13} />
          </a>
        </div>
      </footer>
    </section>
  );
}
