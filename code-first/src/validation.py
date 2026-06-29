from __future__ import annotations
import re
from .models import Order


class ValidationError(Exception):
    pass


_CEP_PATTERN = re.compile(r"^\d{5}-\d{3}$")


def validate_order(order: Order) -> None:
    if len(order.cart) == 0:
        raise ValidationError("Cart must contain at least one item.")

    if len(order.coupons) > 3:
        raise ValidationError(
            "A pricing call must not include more than three coupons."
        )

    seen_coupon_types = set()
    for coupon in order.coupons:
        if coupon.coupon_type in seen_coupon_types:
            raise ValidationError(
                "A pricing call must not include more than one coupon of "
                "the same coupon_type."
            )
        seen_coupon_types.add(coupon.coupon_type)

    if not _CEP_PATTERN.match(order.delivery_context.delivery_cep):
        raise ValidationError(
            "delivery_cep must match the format 00000-000."
        )

    if order.points_to_redeem < 0:
        raise ValidationError("points_to_redeem must not be negative.")

    if order.points_to_redeem > order.customer.points_balance:
        raise ValidationError(
            "points_to_redeem must not exceed the customer's points_balance."
        )
