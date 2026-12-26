import {
  House,
  Utensils,
  ShoppingBag,
  MessageCircle,
  Clock,
  Settings,
  LogOut,
  ShieldCheck,
  Info,
} from "lucide-react";
import { NavLink } from "react-router-dom";
import TwiggyLogo from "./TwiggyLogo";

const navigation = [
  { label: "Overview", icon: House, to: "/", end: true },
  { label: "Restaurants", icon: Utensils, to: "/restaurants" },
  { label: "Genie AI", icon: MessageCircle, to: "/genie" },
  { label: "My Orders", icon: ShoppingBag, to: "/orders" },
  { label: "Recent activity", icon: Clock, to: "/activity" },
  { label: "Settings", icon: Settings, to: "/settings" },
  { label: "About", icon: Info, to: "/about" },
];

const DIET_LABELS = {
  veg: "Veg",
  eggetarian: "Eggetarian",
  nonveg: "Non-veg",
  jain: "Jain",
};

export default function Sidebar({ profile, onLogout }) {
  const initials = (profile?.name || "Twiggy User")
    .split(" ")
    .filter(Boolean)
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <aside className="sidebar">
      <div className="brand">
        <TwiggyLogo size={36} light />
      </div>

      {/* User profile pinned right at the top — always visible without scrolling */}
      <div className="sidebar-profile-card">
        <div className="avatar">{initials}</div>
        <div className="profile-meta">
          <strong>{profile?.name || "Twiggy User"}</strong>
          <small>{profile?.city || "Food explorer"}</small>
          {profile?.diet && (
            <span className="sidebar-diet-chip">
              <ShieldCheck size={10} /> {DIET_LABELS[profile.diet] || profile.diet}
            </span>
          )}
        </div>
      </div>

      <div className="workspace-label">MENU</div>

      <nav className="sidebar-nav">
        {navigation.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.label}
              to={item.to}
              end={item.end}
              className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
            >
              <Icon size={18} />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      {onLogout && (
        <div className="sidebar-footer">
          <button
            type="button"
            className="sidebar-logout-btn"
            onClick={onLogout}
          >
            <LogOut size={16} />
            <span>Log out</span>
          </button>
        </div>
      )}
    </aside>
  );
}
