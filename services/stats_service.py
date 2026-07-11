from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlmodel import Session, select

from database.models import Order, OrderItem, Product, ProductImage, User
from database.models.stats import (
    AdminStats,
    CatalogStats,
    CustomerStats,
    LowStockProduct,
    OrderCountStats,
    RecentOrder,
    RevenueStats,
    TopProduct,
)

# Statuses that count towards revenue (money actually collected).
REVENUE_STATUSES = ("paid", "shipped", "delivered")


class StatsService:
    @staticmethod
    async def get_admin_stats(
        session: Session,
        low_stock_threshold: int = 5,
    ) -> AdminStats:
        now = datetime.now(timezone.utc)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        week_start = now - timedelta(days=7)
        month_start = now - timedelta(days=30)

        def revenue_since(since: datetime | None) -> int:
            statement = select(func.coalesce(func.sum(Order.total_cents), 0)).where(
                Order.status.in_(REVENUE_STATUSES)
            )
            if since is not None:
                statement = statement.where(Order.created_at >= since)
            return int(session.exec(statement).one())

        revenue = RevenueStats(
            today_cents=revenue_since(today_start),
            last_7_days_cents=revenue_since(week_start),
            last_30_days_cents=revenue_since(month_start),
            all_time_cents=revenue_since(None),
        )

        status_rows = session.exec(
            select(Order.status, func.count(Order.id)).group_by(Order.status)
        ).all()
        status_counts = {status: int(count) for status, count in status_rows}
        orders = OrderCountStats(
            total=sum(status_counts.values()),
            today=int(
                session.exec(
                    select(func.count(Order.id)).where(
                        Order.created_at >= today_start
                    )
                ).one()
            ),
            pending=status_counts.get("pending", 0),
            paid=status_counts.get("paid", 0),
            shipped=status_counts.get("shipped", 0),
            delivered=status_counts.get("delivered", 0),
            cancelled=status_counts.get("cancelled", 0),
            refunded=status_counts.get("refunded", 0),
        )

        customers = CustomerStats(
            total=int(
                session.exec(
                    select(func.count(User.id)).where(User.is_admin == False)  # noqa: E712
                ).one()
            ),
            new_last_30_days=int(
                session.exec(
                    select(func.count(User.id))
                    .where(User.is_admin == False)  # noqa: E712
                    .where(User.created_at >= month_start)
                ).one()
            ),
        )

        catalog = CatalogStats(
            active_products=int(
                session.exec(
                    select(func.count(Product.id)).where(Product.is_active == True)  # noqa: E712
                ).one()
            ),
            hidden_products=int(
                session.exec(
                    select(func.count(Product.id)).where(Product.is_active == False)  # noqa: E712
                ).one()
            ),
            out_of_stock=int(
                session.exec(
                    select(func.count(Product.id))
                    .where(Product.is_active == True)  # noqa: E712
                    .where(Product.stock == 0)
                ).one()
            ),
            low_stock=int(
                session.exec(
                    select(func.count(Product.id))
                    .where(Product.is_active == True)  # noqa: E712
                    .where(Product.stock > 0)
                    .where(Product.stock <= low_stock_threshold)
                ).one()
            ),
        )

        low_stock_rows = session.exec(
            select(Product)
            .where(Product.is_active == True)  # noqa: E712
            .where(Product.stock <= low_stock_threshold)
            .order_by(Product.stock.asc(), Product.updated_at.desc())
            .limit(8)
        ).all()
        primary_image_by_product: dict[int, str] = {}
        if low_stock_rows:
            image_rows = session.exec(
                select(ProductImage)
                .where(
                    ProductImage.product_id.in_(
                        [product.id for product in low_stock_rows]
                    )
                )
                .order_by(
                    ProductImage.is_primary.desc(), ProductImage.sort_order.asc()
                )
            ).all()
            for image in image_rows:
                primary_image_by_product.setdefault(image.product_id, image.url)
        low_stock_products = [
            LowStockProduct(
                id=product.id,
                name=product.name,
                slug=product.slug,
                stock=product.stock,
                is_active=product.is_active,
                image_url=primary_image_by_product.get(product.id),
            )
            for product in low_stock_rows
        ]

        recent_rows = session.exec(
            select(Order, User.email, func.count(OrderItem.id))
            .join(User, User.id == Order.user_id)
            .join(OrderItem, OrderItem.order_id == Order.id, isouter=True)
            .group_by(Order.id, User.email)
            .order_by(Order.created_at.desc())
            .limit(8)
        ).all()
        recent_orders = [
            RecentOrder(
                id=order.id,
                user_email=email,
                total_cents=order.total_cents,
                status=order.status,
                item_count=int(item_count),
                created_at=order.created_at,
            )
            for order, email, item_count in recent_rows
        ]

        top_rows = session.exec(
            select(
                OrderItem.product_id,
                OrderItem.product_name,
                func.sum(OrderItem.quantity),
                func.sum(OrderItem.quantity * OrderItem.unit_price_cents),
            )
            .join(Order, Order.id == OrderItem.order_id)
            .where(Order.status.in_(REVENUE_STATUSES))
            .where(Order.created_at >= month_start)
            .group_by(OrderItem.product_id, OrderItem.product_name)
            .order_by(func.sum(OrderItem.quantity * OrderItem.unit_price_cents).desc())
            .limit(5)
        ).all()
        top_products = [
            TopProduct(
                product_id=product_id,
                name=name,
                units_sold=int(units),
                revenue_cents=int(revenue_cents),
            )
            for product_id, name, units, revenue_cents in top_rows
        ]

        return AdminStats(
            revenue=revenue,
            orders=orders,
            customers=customers,
            catalog=catalog,
            low_stock_products=low_stock_products,
            recent_orders=recent_orders,
            top_products=top_products,
        )
