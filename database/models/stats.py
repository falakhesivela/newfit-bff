from datetime import datetime
from typing import Optional

from sqlmodel import SQLModel


class RevenueStats(SQLModel):
    today_cents: int = 0
    last_7_days_cents: int = 0
    last_30_days_cents: int = 0
    all_time_cents: int = 0
    currency: str = "ZAR"


class OrderCountStats(SQLModel):
    total: int = 0
    today: int = 0
    pending: int = 0
    paid: int = 0
    shipped: int = 0
    delivered: int = 0
    cancelled: int = 0
    refunded: int = 0


class CustomerStats(SQLModel):
    total: int = 0
    new_last_30_days: int = 0


class CatalogStats(SQLModel):
    active_products: int = 0
    hidden_products: int = 0
    out_of_stock: int = 0
    low_stock: int = 0


class LowStockProduct(SQLModel):
    id: int
    name: str
    slug: str
    stock: int
    is_active: bool
    image_url: Optional[str] = None


class RecentOrder(SQLModel):
    id: int
    user_email: str
    total_cents: int
    status: str
    item_count: int
    created_at: datetime


class TopProduct(SQLModel):
    product_id: Optional[int] = None
    name: str
    units_sold: int
    revenue_cents: int


class AdminStats(SQLModel):
    revenue: RevenueStats
    orders: OrderCountStats
    customers: CustomerStats
    catalog: CatalogStats
    low_stock_products: list[LowStockProduct] = []
    recent_orders: list[RecentOrder] = []
    top_products: list[TopProduct] = []
