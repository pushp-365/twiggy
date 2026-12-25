
import { Search, MapPin } from "lucide-react";

export default function Header({ profile, search, onSearch }) {
  return (
    <header className="header">
      <div>
        <div className="location">
          <MapPin size={15} />
          DELIVERY LOCATION
        </div>
        <strong>{profile?.city || "Your city"}</strong>
      </div>

      <div className="header-actions">
        <div className="search-box">
          <Search size={17} />
          <input value={search} onChange={(event) => onSearch(event.target.value)} placeholder="Search restaurants..." aria-label="Search restaurants" />
        </div>
      </div>
    </header>
  );
}
