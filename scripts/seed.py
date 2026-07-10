"""Idempotent seed data for categories, products, and an admin user."""

import os

from sqlmodel import Session, select

from database.models import Category, Product, ProductImage, User
from database.session import engine
from utils.password_hashing import hash_password

CATEGORIES = [
    {"name": "Outerwear", "slug": "outerwear"},
    {"name": "Knitwear", "slug": "knitwear"},
    {"name": "Shirts", "slug": "shirts"},
    {"name": "Trousers", "slug": "trousers"},
    {"name": "Dresses", "slug": "dresses"},
    {"name": "Accessories", "slug": "accessories"},
]

PRODUCTS = [
    {
        "slug": "camel-wool-overcoat",
        "name": "Camel Wool Overcoat",
        "price_cents": 48000,
        "category": "Outerwear",
        "colors": ["#c19a6b", "#36454f"],
        "image": "/products/wool-coat.png",
        "badge": "Bestseller",
        "description": "An oversized double-faced wool coat with a relaxed drop shoulder and a clean, collarless neckline. Cut for layering through the colder months.",
        "details": [
            "Relaxed oversized fit",
            "Concealed front placket",
            "Welt pockets at the hip",
            "Fully lined body",
        ],
        "materials": "90% virgin wool, 10% cashmere",
        "sizes": ["XS", "S", "M", "L", "XL"],
        "stock": 25,
    },
    {
        "slug": "ivory-linen-blazer",
        "name": "Ivory Linen Blazer",
        "price_cents": 32000,
        "category": "Outerwear",
        "colors": ["#fffff0"],
        "image": "/products/linen-blazer.png",
        "badge": "New",
        "description": "A softly tailored single-breasted blazer in midweight linen. Unstructured shoulders keep it easy while the shape stays sharp.",
        "details": [
            "Single-breasted, two-button front",
            "Patch pockets",
            "Half-lined for breathability",
            "Natural horn buttons",
        ],
        "materials": "100% European linen",
        "sizes": ["XS", "S", "M", "L", "XL"],
        "stock": 20,
    },
    {
        "slug": "charcoal-silk-slip-dress",
        "name": "Charcoal Silk Slip Dress",
        "price_cents": 26000,
        "category": "Dresses",
        "colors": ["#36454f"],
        "image": "/products/silk-dress.png",
        "badge": "Limited",
        "description": "A bias-cut slip dress in washed silk that moves with you. Adjustable straps and a fluid midi length for day or evening.",
        "details": [
            "Bias cut for natural drape",
            "Adjustable spaghetti straps",
            "Midi length",
            "French seam finish",
        ],
        "materials": "100% washed mulberry silk",
        "sizes": ["XS", "S", "M", "L"],
        "stock": 12,
    },
    {
        "slug": "oatmeal-cashmere-knit",
        "name": "Oatmeal Cashmere Knit",
        "price_cents": 29000,
        "category": "Knitwear",
        "colors": ["#d9cba9"],
        "image": "/products/cashmere-knit.png",
        "badge": "Bestseller",
        "description": "A grandpa-weight cashmere crewneck with ribbed trims and a relaxed body. The kind of sweater you reach for every day.",
        "details": [
            "Mid-weight 7-gauge knit",
            "Ribbed crewneck, cuffs and hem",
            "Relaxed fit",
            "Fully fashioned seams",
        ],
        "materials": "100% grade-A Mongolian cashmere",
        "sizes": ["XS", "S", "M", "L", "XL"],
        "stock": 30,
    },
    {
        "slug": "black-pleated-trousers",
        "name": "Black Pleated Trousers",
        "price_cents": 21000,
        "category": "Trousers",
        "colors": ["#000000"],
        "image": "/products/wide-trousers.png",
        "badge": None,
        "description": "High-rise wide-leg trousers with a single front pleat and a pressed crease. Tailored in a fluid wool blend that drapes beautifully.",
        "details": [
            "High-rise, wide leg",
            "Single forward pleat",
            "Side slant pockets",
            "Hook-and-bar closure",
        ],
        "materials": "70% wool, 30% viscose",
        "sizes": ["24", "26", "28", "30", "32"],
        "stock": 18,
    },
    {
        "slug": "white-poplin-shirt",
        "name": "White Poplin Shirt",
        "price_cents": 15000,
        "category": "Shirts",
        "colors": ["#ffffff"],
        "image": "/products/cotton-shirt.png",
        "badge": "New",
        "description": "An oversized cotton poplin shirt with a crisp hand and a relaxed boyfriend fit. A wardrobe foundation that wears with everything.",
        "details": [
            "Oversized boyfriend fit",
            "Mother-of-pearl buttons",
            "Curved hem",
            "Single chest pocket",
        ],
        "materials": "100% organic cotton poplin",
        "sizes": ["XS", "S", "M", "L", "XL"],
        "stock": 40,
    },
    {
        "slug": "tan-leather-tote",
        "name": "Tan Leather Tote",
        "price_cents": 39000,
        "category": "Accessories",
        "colors": ["#d2b48c"],
        "image": "/products/leather-bag.png",
        "badge": None,
        "description": "A structured tote in vegetable-tanned leather that softens with age. Roomy enough for everyday carry with a clean, architectural shape.",
        "details": [
            "Vegetable-tanned full-grain leather",
            "Suede-lined interior",
            "Magnetic top closure",
            "Interior zip pocket",
        ],
        "materials": "Full-grain Italian leather",
        "sizes": ["One Size"],
        "stock": 15,
    },
    {
        "slug": "grey-wool-scarf",
        "name": "Grey Wool Scarf",
        "price_cents": 9500,
        "category": "Accessories",
        "colors": ["#808080"],
        "image": "/products/wool-scarf.png",
        "badge": None,
        "description": "An extra-long brushed wool scarf with fringed ends. Lightweight warmth that wraps and layers without bulk.",
        "details": [
            "Extra-long 220cm length",
            "Brushed for softness",
            "Hand-knotted fringe",
            "Woven in Scotland",
        ],
        "materials": "100% lambswool",
        "sizes": ["One Size"],
        "stock": 50,
    },
]

# Override these in any non-local environment via env vars.
ADMIN_EMAIL = os.getenv("SEED_ADMIN_EMAIL", "admin@khatha.local")
ADMIN_PASSWORD = os.getenv("SEED_ADMIN_PASSWORD", "admin12345")


def seed_categories(session: Session) -> dict[str, int]:
    category_ids: dict[str, int] = {}
    for category_data in CATEGORIES:
        existing = session.exec(
            select(Category).where(Category.slug == category_data["slug"])
        ).first()
        if existing:
            category_ids[category_data["name"]] = existing.id
            continue

        category = Category(**category_data)
        session.add(category)
        session.commit()
        session.refresh(category)
        category_ids[category_data["name"]] = category.id

    return category_ids


def seed_products(session: Session, category_ids: dict[str, int]) -> None:
    for product_data in PRODUCTS:
        existing = session.exec(
            select(Product).where(Product.slug == product_data["slug"])
        ).first()
        if existing:
            if existing.currency != "ZAR":
                existing.currency = "ZAR"
                session.add(existing)
                session.commit()
            continue

        image_url = product_data.pop("image")
        category_name = product_data.pop("category")
        product = Product(
            **product_data,
            category_id=category_ids[category_name],
            currency="ZAR",
            is_active=True,
        )
        session.add(product)
        session.flush()
        session.add(
            ProductImage(
                product_id=product.id,
                url=image_url,
                alt_text=product.name,
                sort_order=0,
                is_primary=True,
            )
        )
        session.commit()


def seed_admin(session: Session) -> None:
    existing = session.exec(select(User).where(User.email == ADMIN_EMAIL)).first()
    if existing:
        return

    session.add(
        User(
            email=ADMIN_EMAIL,
            full_name="Admin User",
            is_admin=True,
            is_active=True,
            hashed_password=hash_password(ADMIN_PASSWORD),
        )
    )
    session.commit()


def main() -> None:
    with Session(engine) as session:
        category_ids = seed_categories(session)
        seed_products(session, category_ids)
        seed_admin(session)
    print("Seed completed.")


if __name__ == "__main__":
    main()
