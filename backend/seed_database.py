import argparse
import json
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL missing from .env")

DATABASE_URL = (
    DATABASE_URL.replace("postgresql+psycopg://", "postgresql://", 1)
    .replace("postgres://", "postgresql://", 1)
)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"


def load_json(filename: str):
    path = DATA_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def seed_database(force: bool = False):
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")

    restaurant_ids = {r["id"] for r in restaurants}
    dish_ids = [d["id"] for d in dishes]

    if len(restaurant_ids) != len(restaurants):
        raise ValueError("Duplicate restaurant IDs found")
    if len(set(dish_ids)) != len(dish_ids):
        raise ValueError("Duplicate dish IDs found")

    orphan_dishes = [d["id"] for d in dishes if d["restaurant_id"] not in restaurant_ids]
    if orphan_dishes:
        raise ValueError(f"Unknown restaurant references: {orphan_dishes[:5]}")

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM restaurants")
            existing_restaurants = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM dishes")
            existing_dishes = cur.fetchone()[0]
            cur.execute("""
                SELECT COUNT(*)
                FROM dishes d
                LEFT JOIN restaurants r ON d.restaurant_id = r.id
                WHERE r.id IS NULL
            """)
            existing_orphans = cur.fetchone()[0]

            if (
                not force
                and existing_restaurants == len(restaurants)
                and existing_dishes == len(dishes)
                and existing_orphans == 0
            ):
                print(
                    f"Database already seeded cleanly ({existing_restaurants} restaurants, "
                    f"{existing_dishes} dishes, 0 orphans). Skipping reseed. Use --force to overwrite."
                )
                return

            print("Importing restaurants...")
            cur.executemany(
                """
                INSERT INTO restaurants (
                    id, name, city, cuisine, description,
                    lat, lng, rating, open_hours,
                    is_open, price_band
                )
                VALUES (
                    %(id)s, %(name)s, %(city)s, %(cuisine)s,
                    %(description)s, %(lat)s, %(lng)s,
                    %(rating)s, %(open_hours)s,
                    %(is_open)s, %(price_band)s
                )
                ON CONFLICT (id) DO UPDATE SET
                    name = EXCLUDED.name,
                    city = EXCLUDED.city,
                    cuisine = EXCLUDED.cuisine,
                    description = EXCLUDED.description,
                    lat = EXCLUDED.lat,
                    lng = EXCLUDED.lng,
                    rating = EXCLUDED.rating,
                    open_hours = EXCLUDED.open_hours,
                    is_open = EXCLUDED.is_open,
                    price_band = EXCLUDED.price_band
                """,
                restaurants,
            )

            print("Importing dishes...")
            cur.executemany(
                """
                INSERT INTO dishes (
                    id, restaurant_id, name, veg_type,
                    jain_friendly, spice_level, allergens,
                    price, prep_minutes, rating
                )
                VALUES (
                    %(id)s, %(restaurant_id)s, %(name)s,
                    %(veg_type)s, %(jain_friendly)s,
                    %(spice_level)s, %(allergens)s,
                    %(price)s, %(prep_minutes)s, %(rating)s
                )
                ON CONFLICT (id) DO UPDATE SET
                    restaurant_id = EXCLUDED.restaurant_id,
                    name = EXCLUDED.name,
                    veg_type = EXCLUDED.veg_type,
                    jain_friendly = EXCLUDED.jain_friendly,
                    spice_level = EXCLUDED.spice_level,
                    allergens = EXCLUDED.allergens,
                    price = EXCLUDED.price,
                    prep_minutes = EXCLUDED.prep_minutes,
                    rating = EXCLUDED.rating
                """,
                dishes,
            )

            cur.execute("SELECT COUNT(*) FROM restaurants")
            restaurant_count = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM dishes")
            dish_count = cur.fetchone()[0]
            cur.execute("""
                SELECT COUNT(*)
                FROM dishes d
                LEFT JOIN restaurants r ON d.restaurant_id = r.id
                WHERE r.id IS NULL
            """)
            orphan_count = cur.fetchone()[0]

    print("\n========== SEEDING COMPLETE ==========")
    print(f"Restaurants:   {restaurant_count}")
    print(f"Dishes:        {dish_count}")
    print(f"Orphan dishes: {orphan_count}")

    if restaurant_count != 120 or dish_count != 3000:
        raise RuntimeError("Dataset counts do not match expected values")
    if orphan_count:
        raise RuntimeError("Invalid restaurant references found")

    print("Database verification PASSED!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed Twiggy Genie PostgreSQL database.")
    parser.add_argument("--force", action="store_true", help="Re-upsert dataset even if counts match.")
    args = parser.parse_args()
    seed_database(force=args.force)
