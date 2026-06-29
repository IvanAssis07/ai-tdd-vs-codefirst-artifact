from __future__ import annotations
from .models import (
    Order, PricingResult, CouponType, RejectedCoupon, RejectionReason,
)
from .validation import validate_order
from .steps import (
    compute_gross_subtotal,
    apply_item_promotions,
    apply_coupons,
    apply_vip_tier_multiplier,
    apply_points_redemption,
    compute_shipping,
    shipping_free_without_coupon,
    compute_payment_adjustment,
    finalize_order,
)


def price_order(order: Order) -> PricingResult:
    validate_order(order)

    gross_subtotal = compute_gross_subtotal(order.cart)
    promoted_subtotal = apply_item_promotions(order.cart)

    coupon_result = apply_coupons(
        order.coupons, promoted_subtotal, order.customer, order.cart,
    )
    subtotal_after_coupons = coupon_result.discounted_subtotal

    if coupon_result.vip_base_discount is not None:
        subtotal_after_vip = apply_vip_tier_multiplier(
            subtotal_after_coupons, coupon_result.vip_base_discount, order.customer.tier,
        )
    else:
        subtotal_after_vip = subtotal_after_coupons

    subtotal_after_points = apply_points_redemption(subtotal_after_vip, order.points_to_redeem)

    total_items = sum(item.quantity for item in order.cart)
    shipping_applied = compute_shipping(
        subtotal_after_points,
        order.delivery_context.delivery_cep,
        total_items,
        order.customer.tier,
        coupon_result.free_shipping_flag,
    )

    applied_coupons = list(coupon_result.applied_coupons)
    rejected_coupons = list(coupon_result.rejected_coupons)
    free_shipping_coupon = next(
        (coupon for coupon in order.coupons if coupon.coupon_type == CouponType.FREE_SHIPPING),
        None,
    )
    if free_shipping_coupon is not None:
        # Step 3 provisionally records the Free Shipping coupon as applied, in
        # its catalog-order position (US-14); Step 5 is the authoritative
        # finalizer of its fate (US-21). On rejection it is removed from
        # applied_coupons in place; on acceptance its catalog position is
        # already correct and needs no further change (US-26).
        if shipping_free_without_coupon(order.customer.tier, subtotal_after_points):
            applied_coupons = [
                coupon_id for coupon_id in applied_coupons
                if coupon_id != free_shipping_coupon.coupon_id
            ]
            rejected_coupons.append(
                RejectedCoupon(
                    coupon_id=free_shipping_coupon.coupon_id,
                    reason=RejectionReason.SHIPPING_FREE_REDUNDANT,
                )
            )

    combined = subtotal_after_points + shipping_applied
    payment_result = compute_payment_adjustment(combined, order.payment_method)

    finalization = finalize_order(
        payment_result.final_pre_round, order.customer, order.points_to_redeem,
    )

    discount_applied = gross_subtotal - subtotal_after_points

    return PricingResult(
        final_total=finalization.final_total,
        gross_subtotal=gross_subtotal,
        discount_applied=discount_applied,
        shipping_applied=shipping_applied,
        payment_adjustment=payment_result.payment_adjustment,
        points_redeemed=order.points_to_redeem,
        points_earned=finalization.points_earned,
        applied_coupons=applied_coupons,
        rejected_coupons=rejected_coupons,
    )
