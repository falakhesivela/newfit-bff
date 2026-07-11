from contextlib import asynccontextmanager
from fastapi import FastAPI
from database.migrations import run_migrations
from routes.auth import router as auth_router
from routes.product import router as product_router
from routes.category import router as category_router
from routes.cart import router as cart_router
from routes.wishlist import router as wishlist_router
from routes.order import router as order_router
from routes.webhooks import router as webhooks_router
from routes.uploads import router as uploads_router
from routes.admin import router as admin_router
from routes.shipping import router as shipping_router
from routes.promotion import router as promotion_router
from routes.discount import router as discount_router
from routes.review import router as review_router
from routes.newsletter import router as newsletter_router
from routes.address import router as address_router
from fastapi.middleware.cors import CORSMiddleware


@asynccontextmanager
async def lifespan(_app: FastAPI):
    run_migrations()
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(auth_router)
app.include_router(product_router)
app.include_router(category_router)
app.include_router(cart_router)
app.include_router(wishlist_router)
app.include_router(order_router)
app.include_router(webhooks_router)
app.include_router(uploads_router)
app.include_router(admin_router)
app.include_router(shipping_router)
app.include_router(promotion_router)
app.include_router(discount_router)
app.include_router(review_router)
app.include_router(newsletter_router)
app.include_router(address_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "https://www.newfit.co.za",
        "https://newfit.co.za",
        "https://langa-shop.vercel.app",
    ],
    allow_origin_regex=r"https://langa-shop-.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


def main():
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)


if __name__ == "__main__":
    main()
