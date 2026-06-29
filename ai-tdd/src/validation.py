from __future__ import annotations
import re
from .models import Order

_CEP_PATTERN = re.compile(r"^\d{5}-\d{3}$")


def validate_order(order: Order) -> None:
    if not order.cart:
        raise ValueError("Cart must contain at least one item.")
    if not _CEP_PATTERN.match(order.delivery_context.delivery_cep):
        raise ValueError("delivery_cep must match the format 00000-000.")
    if order.points_to_redeem < 0:
        raise ValueError("points_to_redeem must not be negative.")
    if order.points_to_redeem > order.customer.points_balance:
        raise ValueError("points_to_redeem must not exceed customer.points_balance.")
    if len(order.coupons) > 3:
        raise ValueError("coupons must not contain more than three entries.")
    coupon_types = [coupon.coupon_type for coupon in order.coupons]
    if len(coupon_types) != len(set(coupon_types)):
        raise ValueError("coupons must not contain duplicate coupon_type values.")
