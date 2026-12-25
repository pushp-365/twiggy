export const CUISINE_IMAGES = {
  Biryani: "/images/biryani.jpg",
  Chinese: "/images/chinese.jpg",
  Desserts: "/images/desserts.jpg",
  Healthy: "/images/healthy.jpg",
  "North Indian": "/images/north-indian.jpg",
  Seafood: "/images/seafood.jpg",
  "South Indian": "/images/south-indian.jpg",
  "Street Food": "/images/street-food.jpg",
};

export const HERO_IMAGE = "/images/hero-feast.jpg";

// Exact dish-specific local photography overrides.
// Drop any extra `<dish-slug>.jpg` into `public/images/dishes/` and map it here.
export const DISH_IMAGES = {
  dabeli: "/images/dishes/dabeli.jpg",
  "vada pav": "/images/dishes/vada-pav.jpg",
  "pav bhaji": "/images/dishes/pav-bhaji.jpg",
  "pani puri": "/images/dishes/pani-puri.jpg",
  "bhel puri": "/images/street-food.jpg",
  "sprouts chaat": "/images/healthy.jpg",
  "aloo paratha": "/images/north-indian.jpg",
  "chole bhature": "/images/north-indian.jpg",
  "butter chicken": "/images/north-indian.jpg",
  "dal makhani": "/images/north-indian.jpg",
  "kadai paneer": "/images/north-indian.jpg",
  "paneer butter masala": "/images/north-indian.jpg",
  "rogan josh": "/images/north-indian.jpg",
  "chicken kathi roll": "/images/north-indian.jpg",
  "veg thali": "/images/north-indian.jpg",
  "veg thali (coastal)": "/images/seafood.jpg",
  "hyderabadi chicken biryani": "/images/biryani.jpg",
  "veg dum biryani": "/images/biryani.jpg",
  "paneer biryani": "/images/biryani.jpg",
  "egg biryani": "/images/biryani.jpg",
  "mutton biryani": "/images/biryani.jpg",
  "jeera rice": "/images/biryani.jpg",
  "lemon rice": "/images/south-indian.jpg",
  "masala dosa": "/images/south-indian.jpg",
  "mysore masala dosa": "/images/south-indian.jpg",
  "idli sambar": "/images/south-indian.jpg",
  "medu vada": "/images/south-indian.jpg",
  "rava upma": "/images/south-indian.jpg",
  "veg hakka noodles": "/images/chinese.jpg",
  "veg manchurian": "/images/chinese.jpg",
  "schezwan fried rice": "/images/chinese.jpg",
  "egg fried rice": "/images/chinese.jpg",
  "kung pao chicken": "/images/chinese.jpg",
  "chilli paneer": "/images/chinese.jpg",
  "prawn curry": "/images/seafood.jpg",
  "fish fry": "/images/seafood.jpg",
  "crab masala": "/images/seafood.jpg",
  "chettinad chicken": "/images/seafood.jpg",
  "quinoa salad": "/images/healthy.jpg",
  "paneer tikka salad": "/images/healthy.jpg",
  "grilled chicken bowl": "/images/healthy.jpg",
  "millet khichdi": "/images/healthy.jpg",
  "gulab jamun": "/images/desserts.jpg",
  rasmalai: "/images/desserts.jpg",
  "chocolate brownie": "/images/desserts.jpg",
  "fruit custard": "/images/desserts.jpg",
  "peanut chikki": "/images/desserts.jpg",
};

export const CUISINE_CARDS = [
  { name: "Biryani", image: "/images/biryani.jpg", tagline: "Fragrant & rich" },
  { name: "North Indian", image: "/images/north-indian.jpg", tagline: "Curries & naan" },
  { name: "South Indian", image: "/images/south-indian.jpg", tagline: "Crispy dosas" },
  { name: "Street Food", image: "/images/street-food.jpg", tagline: "Tangy & bold" },
  { name: "Chinese", image: "/images/chinese.jpg", tagline: "Wok-tossed" },
  { name: "Healthy", image: "/images/healthy.jpg", tagline: "Fresh bowls" },
  { name: "Seafood", image: "/images/seafood.jpg", tagline: "Coastal spice" },
  { name: "Desserts", image: "/images/desserts.jpg", tagline: "Sweet treats" },
];

export function getCuisineImage(cuisine) {
  if (!cuisine) return HERO_IMAGE;
  if (CUISINE_IMAGES[cuisine]) return CUISINE_IMAGES[cuisine];
  const lower = cuisine.toLowerCase();
  const match = Object.keys(CUISINE_IMAGES).find(
    (key) => key.toLowerCase() === lower || lower.includes(key.toLowerCase())
  );
  return match ? CUISINE_IMAGES[match] : HERO_IMAGE;
}

export function getDishImage(dishName, fallbackCuisine) {
  const base = (dishName || "")
    .replace(/\s*\([^)]*\)\s*$/, "")
    .trim()
    .toLowerCase();
  if (DISH_IMAGES[base]) return DISH_IMAGES[base];

  const lower = (dishName || "").toLowerCase();
  if (lower.includes("dabeli")) return DISH_IMAGES.dabeli;
  if (lower.includes("vada pav")) return DISH_IMAGES["vada pav"];
  if (lower.includes("pav bhaji")) return DISH_IMAGES["pav bhaji"];
  if (lower.includes("pani puri")) return DISH_IMAGES["pani puri"];
  if (lower.includes("bhel")) return "/images/street-food.jpg";
  if (/(biryani|pulao|jeera rice)/.test(lower)) return "/images/biryani.jpg";
  if (/(dosa|idli|uttapam|vada|sambar|upma|lemon rice)/.test(lower)) return "/images/south-indian.jpg";
  if (/(noodle|manchurian|momos|fried rice|chilli|chili|kung pao|hakka|schezwan)/.test(lower)) return "/images/chinese.jpg";
  if (/(gulab|kulfi|brownie|custard|rasmalai|chikki|halwa|kheer|jalebi|dessert|sweet)/.test(lower)) return "/images/desserts.jpg";
  if (/(salad|bowl|quinoa|sprout|khichdi)/.test(lower)) return "/images/healthy.jpg";
  if (/(prawn|fish|crab|seafood|chettinad)/.test(lower)) return "/images/seafood.jpg";
  if (/(paneer|dal|naan|roti|chole|bhature|butter chicken|rogan|kathi|paratha|thali)/.test(lower)) return "/images/north-indian.jpg";
  return getCuisineImage(fallbackCuisine);
}
