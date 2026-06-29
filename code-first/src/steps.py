from __future__ import annotations
from decimal import ROUND_FLOOR, ROUND_HALF_EVEN, Decimal
from typing import List, Optional
from .models import (
    CartItem, Customer, CustomerTier, Coupon, CouponType, PaymentMethod,
    PaymentMethodType, CouponApplicationResult, PaymentAdjustmentResult,
    FinalizationResult, RejectionReason, RejectedCoupon,
)

_ZERO = Decimal("0")

# Points-to-currency conversion rate: each point abates one cent (US-19).
_POINTS_TO_CURRENCY_RATE = Decimal("0.01")

# Fixed catalog order for Step 3 coupon evaluation (US-09), independent of input order.
_CATALOG_ORDER = {
    CouponType.PERCENTAGE: 0,
    CouponType.FIXED_VALUE: 1,
    CouponType.FREE_SHIPPING: 2,
    CouponType.CATEGORY: 3,
    CouponType.FIRST_PURCHASE: 4,
    CouponType.VIP: 5,
}


def _floor_at_zero(value: Decimal) -> Decimal:
    return value if value > _ZERO else _ZERO


def compute_gross_subtotal(cart: List[CartItem]) -> Decimal:
    return sum((item.unit_price * item.quantity for item in cart), _ZERO)


def _item_post_promo_total(item: CartItem) -> Decimal:
    line_total = item.unit_price * item.quantity
    pct = item.promo_discount_pct or 0
    reduction = line_total * Decimal(pct) / Decimal("100")
    return _floor_at_zero(line_total - reduction)


def apply_item_promotions(cart: List[CartItem]) -> Decimal:
    return sum((_item_post_promo_total(item) for item in cart), _ZERO)


def check_coupon_eligibility(
    coupon: Coupon,
    subtotal: Decimal,
    customer: Customer,
    cart: List[CartItem],
    applied_coupon_types: List[CouponType],
) -> Optional[RejectionReason]:
    if coupon.coupon_type == CouponType.PERCENTAGE:
        return None
    if coupon.coupon_type == CouponType.FIXED_VALUE:
        if customer.tier == CustomerTier.DIAMOND and CouponType.PERCENTAGE in applied_coupon_types:
            return RejectionReason.DIAMOND_EXCLUSIVITY
        if subtotal < coupon.min_subtotal:
            return RejectionReason.MINIMUM_ORDER_NOT_MET
        return None
    if coupon.coupon_type == CouponType.FREE_SHIPPING:
        # Acceptance/rejection against the free-shipping conditions is
        # determined in Step 5 (US-21); Step 3 never rejects it.
        return None
    if coupon.coupon_type == CouponType.CATEGORY:
        if any(item.category == coupon.target_category for item in cart):
            return None
        return RejectionReason.CATEGORY_NOT_ELIGIBLE
    if coupon.coupon_type == CouponType.FIRST_PURCHASE:
        if not customer.is_first_purchase or customer.has_open_order:
            return RejectionReason.FIRST_PURCHASE_BLOCKED
        return None
    if coupon.coupon_type == CouponType.VIP:
        if customer.tier in (CustomerTier.BRONZE, CustomerTier.SILVER):
            return RejectionReason.TIER_INSUFFICIENT
        return None
    raise NotImplementedError(
        f"Eligibility rules for coupon type {coupon.coupon_type} are not yet implemented."
    )


def compute_coupon_effect(
    coupon: Coupon,
    subtotal: Decimal,
    cart: List[CartItem],
) -> Decimal:
    if coupon.coupon_type == CouponType.PERCENTAGE:
        percentual_reduction = subtotal * Decimal(coupon.percent) / Decimal("100")
        return min(percentual_reduction, coupon.max_abatement)
    if coupon.coupon_type == CouponType.FIXED_VALUE:
        return coupon.amount
    if coupon.coupon_type == CouponType.FREE_SHIPPING:
        return _ZERO
    if coupon.coupon_type == CouponType.CATEGORY:
        matching_total = sum(
            (
                _item_post_promo_total(item)
                for item in cart
                if item.category == coupon.target_category
            ),
            _ZERO,
        )
        return matching_total * Decimal(coupon.percent) / Decimal("100")
    if coupon.coupon_type == CouponType.FIRST_PURCHASE:
        return subtotal * Decimal("15") / Decimal("100")
    if coupon.coupon_type == CouponType.VIP:
        return coupon.amount
    raise NotImplementedError(
        f"Effect computation for coupon type {coupon.coupon_type} is not yet implemented."
    )


def apply_coupons(
    coupons: List[Coupon],
    promoted_subtotal: Decimal,
    customer: Customer,
    cart: List[CartItem],
) -> CouponApplicationResult:
    running_subtotal = promoted_subtotal
    applied_coupons: List[str] = []
    rejected_coupons: List[RejectedCoupon] = []
    applied_coupon_types: List[CouponType] = []
    vip_base_discount: Optional[Decimal] = None
    free_shipping_flag = any(
        coupon.coupon_type == CouponType.FREE_SHIPPING for coupon in coupons
    )

    ordered_coupons = sorted(coupons, key=lambda coupon: _CATALOG_ORDER[coupon.coupon_type])

    for coupon in ordered_coupons:
        rejection = check_coupon_eligibility(
            coupon, running_subtotal, customer, cart, applied_coupon_types,
        )
        if rejection is not None:
            rejected_coupons.append(
                RejectedCoupon(coupon_id=coupon.coupon_id, reason=rejection)
            )
            continue

        effect = compute_coupon_effect(coupon, running_subtotal, cart)
        running_subtotal = _floor_at_zero(running_subtotal - effect)
        applied_coupons.append(coupon.coupon_id)
        applied_coupon_types.append(coupon.coupon_type)
        if coupon.coupon_type == CouponType.VIP:
            vip_base_discount = effect

    return CouponApplicationResult(
        discounted_subtotal=running_subtotal,
        applied_coupons=applied_coupons,
        rejected_coupons=rejected_coupons,
        free_shipping_flag=free_shipping_flag,
        vip_base_discount=vip_base_discount,
    )


# Multiplier applied to the VIP base discount per loyalty tier (US-18).
_VIP_TIER_MULTIPLIER = {
    CustomerTier.GOLD: Decimal("1.0"),
    CustomerTier.DIAMOND: Decimal("1.5"),
}


def apply_vip_tier_multiplier(
    subtotal_after_vip: Decimal,
    vip_base_discount: Decimal,
    tier: CustomerTier,
) -> Decimal:
    reverted_subtotal = subtotal_after_vip + vip_base_discount
    effective_discount = vip_base_discount * _VIP_TIER_MULTIPLIER[tier]
    return _floor_at_zero(reverted_subtotal - effective_discount)


def apply_points_redemption(subtotal: Decimal, points_to_redeem: int) -> Decimal:
    if points_to_redeem <= 0:
        return subtotal
    nominal_reduction = Decimal(points_to_redeem) * _POINTS_TO_CURRENCY_RATE
    return _floor_at_zero(subtotal - nominal_reduction)


_REGION_BASE_BY_DIGIT = {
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


def _band_multiplier(total_items: int) -> Decimal:
    if total_items <= 5:
        return Decimal("1.0")
    if total_items <= 15:
        return Decimal("1.5")
    return Decimal("2.0")


# Subtotal (BRL) at/above which shipping is free regardless of any coupon (US-21).
FREE_SHIPPING_SUBTOTAL_THRESHOLD = Decimal("200.00")


def shipping_free_without_coupon(tier: CustomerTier, pre_shipping_total: Decimal) -> bool:
    if tier == CustomerTier.DIAMOND:
        return True
    return pre_shipping_total >= FREE_SHIPPING_SUBTOTAL_THRESHOLD


def compute_shipping(
    pre_shipping_total: Decimal,
    delivery_cep: str,
    total_items: int,
    tier: CustomerTier,
    free_shipping_flag: bool,
) -> Decimal:
    if shipping_free_without_coupon(tier, pre_shipping_total) or free_shipping_flag:
        return _ZERO
    region_base = _REGION_BASE_BY_DIGIT[delivery_cep[0]]
    return region_base * _band_multiplier(total_items)


# Cash-discount rate applied to PIX payments (US-22).
_PIX_DISCOUNT_RATE = Decimal("0.05")

# Installment count up to and including which credit card carries no interest (US-22).
_CREDIT_CARD_INTEREST_FREE_INSTALLMENTS = 6

# Interest rate added per installment beyond the interest-free threshold (US-22).
_CREDIT_CARD_INTEREST_RATE_PER_INSTALLMENT = Decimal("0.02")


def compute_payment_adjustment(
    combined: Decimal,
    payment_method: PaymentMethod,
) -> PaymentAdjustmentResult:
    if payment_method.method_type == PaymentMethodType.PIX:
        adjustment = -(combined * _PIX_DISCOUNT_RATE)
        return PaymentAdjustmentResult(
            final_pre_round=combined + adjustment, payment_adjustment=adjustment,
        )
    if payment_method.method_type == PaymentMethodType.BOLETO:
        return PaymentAdjustmentResult(final_pre_round=combined, payment_adjustment=_ZERO)
    if payment_method.method_type == PaymentMethodType.CREDIT_CARD:
        if payment_method.installments <= _CREDIT_CARD_INTEREST_FREE_INSTALLMENTS:
            return PaymentAdjustmentResult(final_pre_round=combined, payment_adjustment=_ZERO)
        interest_rate = (
            Decimal(payment_method.installments - _CREDIT_CARD_INTEREST_FREE_INSTALLMENTS)
            * _CREDIT_CARD_INTEREST_RATE_PER_INSTALLMENT
        )
        adjustment = combined * interest_rate
        return PaymentAdjustmentResult(
            final_pre_round=combined + adjustment, payment_adjustment=adjustment,
        )
    raise NotImplementedError(
        f"Payment adjustment for method type {payment_method.method_type} is not yet implemented."
    )


# Minimum-order truncation threshold (BRL); a final value strictly between
# zero and this threshold is truncated up to it, discarding the surplus
# discount (US-23).
_MINIMUM_ORDER_THRESHOLD = Decimal("10.00")

# Rounding granularity and mode for the final total (US-24): half-to-even
# (banker's) rounding avoids the upward bias of half-up rounding at scale.
_ROUNDING_QUANTUM = Decimal("0.01")

# Percentage of the final total converted into base loyalty points (US-25).
_POINTS_BASE_RATE = Decimal("0.05")

# Multiplier applied to the base points earned per loyalty tier (US-25).
_TIER_POINTS_MULTIPLIER = {
    CustomerTier.BRONZE: Decimal("1.0"),
    CustomerTier.SILVER: Decimal("1.2"),
    CustomerTier.GOLD: Decimal("1.5"),
    CustomerTier.DIAMOND: Decimal("2.0"),
}


def finalize_order(
    final_pre_round: Decimal,
    customer: Customer,
    points_to_redeem: int,
) -> FinalizationResult:
    truncated = (
        _MINIMUM_ORDER_THRESHOLD
        if _ZERO < final_pre_round < _MINIMUM_ORDER_THRESHOLD
        else final_pre_round
    )
    floored = _floor_at_zero(truncated)
    final_total = floored.quantize(_ROUNDING_QUANTUM, rounding=ROUND_HALF_EVEN)

    base = int((final_total * _POINTS_BASE_RATE).to_integral_value(rounding=ROUND_FLOOR))
    # Redeeming points in this order collapses the tier multiplier to 1.0:
    # the customer cannot accumulate at tier rate and redeem in the same order.
    tier_factor = (
        Decimal("1.0") if points_to_redeem > 0 else _TIER_POINTS_MULTIPLIER[customer.tier]
    )
    points_earned = int((Decimal(base) * tier_factor).to_integral_value(rounding=ROUND_FLOOR))
    if customer.has_open_order:
        points_earned = 0

    return FinalizationResult(final_total=final_total, points_earned=points_earned)
