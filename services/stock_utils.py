"""Helpers for product-level and per-variant (size/color) stock."""

from __future__ import annotations

from typing import Optional

from database.models.product import Product


def variant_key(size: str, color: Optional[str] = None) -> str:
    return f"{size}|{(color or '').strip().lower()}"


def has_variant_stock(product: Product) -> bool:
    return bool(product.variant_stock)


def get_variant_stock(
    product: Product, size: str, color: Optional[str] = None
) -> int:
    """Return available units for a size/color pair.

    When ``variant_stock`` is empty, falls back to product-level ``stock``.
    """
    variants = product.variant_stock or {}
    if not variants:
        return max(0, product.stock)
    return max(0, int(variants.get(variant_key(size, color), 0)))


def total_stock(product: Product) -> int:
    variants = product.variant_stock or {}
    if not variants:
        return max(0, product.stock)
    return max(0, sum(int(qty) for qty in variants.values()))


def set_variant_stock(
    product: Product, size: str, color: Optional[str], quantity: int
) -> None:
    variants = dict(product.variant_stock or {})
    key = variant_key(size, color)
    qty = max(0, int(quantity))
    if qty == 0 and key in variants:
        # Keep explicit zeros so admins can mark a combo as unavailable.
        variants[key] = 0
    else:
        variants[key] = qty
    product.variant_stock = variants
    product.stock = sum(int(v) for v in variants.values())


def adjust_variant_stock(
    product: Product,
    size: str,
    color: Optional[str],
    *,
    delta: int,
) -> None:
    """Add (positive) or deduct (negative) stock for a variant.

    When the product has no variant map, adjusts product-level stock instead.
    """
    if not has_variant_stock(product):
        product.stock = max(0, product.stock + delta)
        return

    key = variant_key(size, color)
    variants = dict(product.variant_stock or {})
    current = int(variants.get(key, 0))
    variants[key] = max(0, current + delta)
    product.variant_stock = variants
    product.stock = sum(int(v) for v in variants.values())


def sync_stock_from_variants(product: Product) -> None:
    """Keep product.stock as the sum of variant quantities when variants exist."""
    variants = product.variant_stock or {}
    if variants:
        product.stock = sum(int(v) for v in variants.values())
