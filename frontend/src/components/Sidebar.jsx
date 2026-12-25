
import {
  House,
  Utensils,
  ShoppingBag,
  MessageCircle,
  Clock,
  Settings,
  Sparkles,
} from "lucide-react";
import { NavLink } from "react-router-dom";

const navigation = [
  { label: "Overview", icon: House, to: "/" },
  { label: "Restaurants", icon: Utensils, to: "/restaurants" },
  { label: "Genie AI", icon: MessageCircle, to: "/genie" },
  { label: "My Orders", icon: ShoppingBag, to: "/orders" },
];

export default function Sidebar({ profile }) {
  const initials = (profile?.name || "Twiggy User").split(" ").map((part) => part[0]).join("").slice(0, 2).toUpperCase();
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-icon">
          <Sparkles size={22} />
        </div>
        <span>twiggy<span className="brand-accent">.</span></span>
      </div>

      <div className="workspace-label">WORKSPACE</div>

      <nav>
        {navigation.map((item) => {
          const Icon = item.icon;

          return (
            <NavLink
              key={item.label}
              to={item.to}
              className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
            >
              <Icon size={19} />
              {item.label}
            </NavLink>
          );
        })}
      </nav>

      <div className="sidebar-bottom">
        <NavLink className="nav-item" to="/activity">
          <Clock size={19} />
          Recent activity
        </NavLink>

        <NavLink className="nav-item" to="/settings">
          <Settings size={19} />
          Settings
        </NavLink>

        <div className="profile">
          <div className="avatar">{initials}</div>
          <div>
            <strong>{profile?.name || "Twiggy User"}</strong>
            <small>{profile?.city || "Food explorer"}</small>
          </div>
        </div>
      </div>
    </aside>
  );
}
