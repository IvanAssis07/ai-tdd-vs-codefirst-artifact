from __future__ import annotations
from decimal import ROUND_HALF_EVEN, Decimal
from typing import List

from .models import (
    CategoryCoupon,
    CouponType,
    CustomerTier,
    FirstPurchaseCoupon,
    FixedValueCoupon,
    FreeShippingCoupon,
    Order,
    PaymentMethodType,
    PercentageCoupon,
    PricingResult,
    RejectedCoupon,
    RejectionReason,
    VIPCoupon,
)
from .validation import validate_order

_CATALOG_ORDER = [
    CouponType.PERCENTAGE,
    CouponType.FIXED_VALUE,
    CouponType.FREE_SHIPPING,
    CouponType.CATEGORY,
    CouponType.FIRST_PURCHASE,
    CouponType.VIP,
]

_VIP_TIER_MULTIPLIER = {
    CustomerTier.GOLD: Decimal("1.0"),
    CustomerTier.DIAMOND: Decimal("1.5"),
}

_TIER_POINTS_FACTOR = {
    CustomerTier.BRONZE: Decimal("1.0"),
    CustomerTier.SILVER: Decimal("1.2"),
    CustomerTier.GOLD: Decimal("1.5"),
    CustomerTier.DIAMOND: Decimal("2.0"),
}

_SHIPPING_REGION_BASE = {
    "0": Decimal("10.00"),
    "1": Decimal("10.00"),
    "2": Decimal("15.00"),
    "3": Decimal("15.00"),
    "4": Decimal("25.00"),
    "5": Decimal("25.00"),
    "6": Decimal("35.00"),
    "7": Decimal("35.00"),
    "8": Decimal("20.00"),
    "9": Decimal("20.00"),
}


def _compute_default_shipping(delivery_cep: str, total_items: int) -> Decimal:
    region_base = _SHIPPING_REGION_BASE[delivery_cep[0]]
    if total_items <= 5:
        band_multiplier = Decimal("1.0")
    elif total_items <= 15:
        band_multiplier = Decimal("1.5")
    else:
        band_multiplier = Decimal("2.0")
    return region_base * band_multiplier


def _apply_clamped_reduction(subtotal: Decimal, amount: Decimal) -> "tuple[Decimal, Decimal]":
    effective = min(amount, subtotal)
    return subtotal - effective, effective


def price_order(order: Order) -> PricingResult:
    validate_order(order)

    gross_subtotal = sum(
        (item.unit_price * item.quantity for item in order.cart),
        Decimal("0"),
    )

    promoted_subtotal = sum(
        (
            item.unit_price
            * item.quantity
            * (Decimal(1) - Decimal(item.promo_discount_pct or 0) / Decimal(100))
            for item in order.cart
        ),
        Decimal("0"),
    )

    subtotal = promoted_subtotal
    discount_applied = gross_subtotal - promoted_subtotal
    applied_coupons: List[str] = []
    rejected_coupons: List[RejectedCoupon] = []
    free_shipping_coupon = None
    free_shipping_insert_index = 0

    diamond_exclusivity_active = order.customer.tier == CustomerTier.DIAMOND and any(
        isinstance(c, PercentageCoupon) for c in order.coupons
    )

    for coupon in sorted(order.coupons, key=lambda c: _CATALOG_ORDER.index(c.coupon_type)):
        if isinstance(coupon, FixedValueCoupon):
            if diamond_exclusivity_active:
                rejected_coupons.append(
                    RejectedCoupon(coupon_id=coupon.coupon_id, reason=RejectionReason.DIAMOND_EXCLUSIVITY)
                )
            elif subtotal >= coupon.min_subtotal:
                subtotal, effective = _apply_clamped_reduction(subtotal, coupon.amount)
                discount_applied += effective
                applied_coupons.append(coupon.coupon_id)
        elif isinstance(coupon, FreeShippingCoupon):
            free_shipping_coupon = coupon
            free_shipping_insert_index = len(applied_coupons)
        elif isinstance(coupon, PercentageCoupon):
            percentual_reduction = subtotal * Decimal(coupon.percent) / Decimal(100)
            reduction = min(percentual_reduction, coupon.max_abatement)
            subtotal, effective = _apply_clamped_reduction(subtotal, reduction)
            discount_applied += effective
            applied_coupons.append(coupon.coupon_id)
        elif isinstance(coupon, CategoryCoupon):
            matching_items_total = sum(
                (
                    item.unit_price
                    * item.quantity
                    * (Decimal(1) - Decimal(item.promo_discount_pct or 0) / Decimal(100))
                    for item in order.cart
                    if item.category == coupon.target_category
                ),
                Decimal("0"),
            )
            if any(item.category == coupon.target_category for item in order.cart):
                reduction = matching_items_total * Decimal(coupon.percent) / Decimal(100)
                subtotal, effective = _apply_clamped_reduction(subtotal, reduction)
                discount_applied += effective
                applied_coupons.append(coupon.coupon_id)
        elif isinstance(coupon, FirstPurchaseCoupon):
            if order.customer.is_first_purchase and not order.customer.has_open_order:
                reduction = subtotal * Decimal(15) / Decimal(100)
                subtotal, effective = _apply_clamped_reduction(subtotal, reduction)
                discount_applied += effective
                applied_coupons.append(coupon.coupon_id)
            else:
                rejected_coupons.append(
                    RejectedCoupon(coupon_id=coupon.coupon_id, reason=RejectionReason.FIRST_PURCHASE_BLOCKED)
                )
        elif isinstance(coupon, VIPCoupon):
            if order.customer.tier in (CustomerTier.GOLD, CustomerTier.DIAMOND):
                multiplied_amount = coupon.amount * _VIP_TIER_MULTIPLIER[order.customer.tier]
                subtotal, effective = _apply_clamped_reduction(subtotal, multiplied_amount)
                discount_applied += effective
                applied_coupons.append(coupon.coupon_id)
            else:
                rejected_coupons.append(
                    RejectedCoupon(coupon_id=coupon.coupon_id, reason=RejectionReason.TIER_INSUFFICIENT)
                )

    points_abatement = Decimal(order.points_to_redeem) / Decimal(100)
    subtotal, effective_points_abatement = _apply_clamped_reduction(subtotal, points_abatement)
    discount_applied += effective_points_abatement

    total_items = sum(item.quantity for item in order.cart)

    if order.customer.tier == CustomerTier.DIAMOND or subtotal >= Decimal("200.00"):
        shipping_applied = Decimal("0.00")
        if free_shipping_coupon is not None:
            rejected_coupons.append(
                RejectedCoupon(
                    coupon_id=free_shipping_coupon.coupon_id,
                    reason=RejectionReason.SHIPPING_FREE_REDUNDANT,
                )
            )
    elif free_shipping_coupon is not None:
        shipping_applied = Decimal("0.00")
        applied_coupons.insert(free_shipping_insert_index, free_shipping_coupon.coupon_id)
    else:
        shipping_applied = _compute_default_shipping(order.delivery_context.delivery_cep, total_items)

    combined = subtotal + shipping_applied
    method = order.payment_method
    if method.method_type == PaymentMethodType.PIX:
        payment_adjustment = -(combined * Decimal("0.05"))
    elif method.method_type == PaymentMethodType.CREDIT_CARD and method.installments > 6:
        interest_rate = Decimal(method.installments - 6) * Decimal("0.02")
        payment_adjustment = combined * interest_rate
    else:
        payment_adjustment = Decimal("0")
    final_total = combined + payment_adjustment
    if Decimal("0") < final_total < Decimal("10.00"):
        final_total = Decimal("10.00")
    if final_total < Decimal("0"):
        final_total = Decimal("0.00")
    final_total = final_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)

    base_points = int(final_total * Decimal("0.05"))
    tier_factor = _TIER_POINTS_FACTOR[order.customer.tier]
    if order.points_to_redeem > 0:
        tier_factor = Decimal("1.0")
    points_earned = int(Decimal(base_points) * tier_factor)
    if order.customer.has_open_order:
        points_earned = 0

    return PricingResult(
        final_total=final_total,
        gross_subtotal=gross_subtotal,
        discount_applied=discount_applied,
        shipping_applied=shipping_applied,
        payment_adjustment=payment_adjustment,
        points_redeemed=order.points_to_redeem,
        points_earned=points_earned,
        applied_coupons=applied_coupons,
        rejected_coupons=rejected_coupons,
    )
