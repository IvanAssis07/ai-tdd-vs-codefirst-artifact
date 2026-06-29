from __future__ import annotations
from decimal import Decimal

import pytest

from src.engine import price_order
from src.models import (
    CartItem,
    Category,
    CategoryCoupon,
    CouponType,
    CustomerTier,
    FixedValueCoupon,
    FreeShippingCoupon,
    PaymentMethod,
    PaymentMethodType,
    PercentageCoupon,
    RejectedCoupon,
    RejectionReason,
    VIPCoupon,
)
from src.validation import ValidationError


def test_price_order_with_empty_cart_raises_validation_error_before_pipeline(make_order):
    order = make_order(cart=[])

    with pytest.raises(ValidationError):
        price_order(order)


def test_price_order_with_malformed_cep_raises_validation_error_before_pipeline(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.BOOKS,
                unit_price=Decimal("10.00"),
                quantity=1,
            ),
        ]
    )
    order.delivery_context.delivery_cep = "01310000"

    with pytest.raises(ValidationError):
        price_order(order)


def test_price_order_with_negative_points_to_redeem_raises_validation_error_before_pipeline(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.BOOKS,
                unit_price=Decimal("10.00"),
                quantity=1,
            ),
        ]
    )
    order.customer.points_balance = 100
    order.points_to_redeem = -1

    with pytest.raises(ValidationError):
        price_order(order)


def test_price_order_with_points_to_redeem_exceeding_balance_raises_validation_error_before_pipeline(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.BOOKS,
                unit_price=Decimal("10.00"),
                quantity=1,
            ),
        ]
    )
    order.customer.points_balance = 100
    order.points_to_redeem = 101

    with pytest.raises(ValidationError):
        price_order(order)


def test_price_order_with_fixed_value_coupon_and_points_redemption_both_exceeding_subtotal_reports_cumulative_effective_discount(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("50.00"),
                quantity=1,
            ),
        ]
    )
    order.customer.points_balance = 2500
    order.coupons = [
        FixedValueCoupon(
            coupon_id="c1",
            coupon_type=CouponType.FIXED_VALUE,
            amount=Decimal("30.00"),
            min_subtotal=Decimal("40.00"),
        ),
    ]
    order.points_to_redeem = 2500

    result = price_order(order)

    assert result.discount_applied == Decimal("50.00")
    assert result.final_total == Decimal("10.00")
    assert result.applied_coupons == ["c1"]
    assert result.rejected_coupons == []


def test_price_order_with_promotions_coupon_and_points_redemption_applied_returns_unmodified_gross_subtotal(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("100.00"),
                quantity=2,
                promo_discount_pct=10,
            ),
        ]
    )
    order.customer.points_balance = 500
    order.coupons = [
        FixedValueCoupon(
            coupon_id="c1",
            coupon_type=CouponType.FIXED_VALUE,
            amount=Decimal("50.00"),
            min_subtotal=Decimal("100.00"),
        ),
    ]
    order.points_to_redeem = 500

    result = price_order(order)

    assert result.gross_subtotal == Decimal("200.00")


def test_price_order_with_vip_coupon_and_diamond_tier_applies_multiplied_discount_through_full_pipeline(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("150.00"),
                quantity=1,
            ),
        ]
    )
    order.customer.tier = CustomerTier.DIAMOND
    order.coupons = [
        VIPCoupon(coupon_id="vip", coupon_type=CouponType.VIP, amount=Decimal("30.00")),
    ]

    result = price_order(order)

    assert result.final_total == Decimal("105.00")
    assert result.discount_applied == Decimal("45.00")
    assert result.applied_coupons == ["vip"]
    assert result.rejected_coupons == []


def test_price_order_without_vip_coupon_leaves_final_total_unaffected_by_tier_multiplier_step(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("100.00"),
                quantity=1,
            ),
        ]
    )
    order.customer.tier = CustomerTier.DIAMOND
    order.coupons = [
        FixedValueCoupon(
            coupon_id="c1",
            coupon_type=CouponType.FIXED_VALUE,
            amount=Decimal("20.00"),
            min_subtotal=Decimal("0.00"),
        ),
    ]

    result = price_order(order)

    assert result.final_total == Decimal("80.00")
    assert result.discount_applied == Decimal("20.00")


def test_price_order_with_diamond_tier_and_free_shipping_coupon_rejects_coupon_as_redundant(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("50.00"),
                quantity=1,
            ),
        ]
    )
    order.customer.tier = CustomerTier.DIAMOND
    order.coupons = [
        FreeShippingCoupon(coupon_id="ship", coupon_type=CouponType.FREE_SHIPPING),
    ]

    result = price_order(order)

    assert result.shipping_applied == Decimal("0.00")
    assert result.applied_coupons == []
    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="ship", reason=RejectionReason.SHIPPING_FREE_REDUNDANT),
    ]


def test_price_order_with_non_diamond_tier_and_subtotal_at_threshold_and_free_shipping_coupon_rejects_coupon_as_redundant_per_story_example(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("200.00"),
                quantity=1,
            ),
        ]
    )
    order.customer.tier = CustomerTier.GOLD
    order.coupons = [
        FreeShippingCoupon(coupon_id="ship", coupon_type=CouponType.FREE_SHIPPING),
    ]

    result = price_order(order)

    assert result.shipping_applied == Decimal("0.00")
    assert result.applied_coupons == []
    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="ship", reason=RejectionReason.SHIPPING_FREE_REDUNDANT),
    ]


def test_price_order_with_non_diamond_tier_and_subtotal_below_threshold_and_free_shipping_coupon_accepts_coupon(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("50.00"),
                quantity=1,
            ),
        ]
    )
    order.customer.tier = CustomerTier.GOLD
    order.coupons = [
        FreeShippingCoupon(coupon_id="ship", coupon_type=CouponType.FREE_SHIPPING),
    ]

    result = price_order(order)

    assert result.shipping_applied == Decimal("0.00")
    assert result.applied_coupons == ["ship"]
    assert result.rejected_coupons == []


def test_price_order_with_default_shipping_engaged_shipping_applied_field_reflects_step_five_computed_cost(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("50.00"),
                quantity=1,
            ),
        ]
    )

    result = price_order(order)

    assert result.shipping_applied == Decimal("10.00")


def test_price_order_with_pix_payment_method_payment_adjustment_field_reflects_step_six_signed_cash_discount(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.BOOKS,
                unit_price=Decimal("100.00"),
                quantity=1,
            ),
        ]
    )
    order.payment_method = PaymentMethod(method_type=PaymentMethodType.PIX, installments=1)

    result = price_order(order)

    assert result.payment_adjustment == Decimal("-5.50")


def test_price_order_with_partial_points_redemption_points_redeemed_field_equals_validated_input(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.FOOD,
                unit_price=Decimal("20.00"),
                quantity=1,
            ),
        ]
    )
    order.customer.points_balance = 500
    order.points_to_redeem = 300

    result = price_order(order)

    assert result.points_redeemed == 300


def test_price_order_with_gold_tier_and_no_redemption_points_earned_field_reflects_step_seven_computed_value(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("80.00"),
                quantity=1,
            ),
        ]
    )
    order.customer.tier = CustomerTier.GOLD

    result = price_order(order)

    assert result.points_earned == 6


def test_price_order_with_free_shipping_and_category_coupons_in_reversed_input_order_applied_coupons_field_preserves_catalog_order(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.BOOKS,
                unit_price=Decimal("50.00"),
                quantity=1,
            ),
        ]
    )
    order.customer.tier = CustomerTier.GOLD
    order.coupons = [
        CategoryCoupon(
            coupon_id="cat",
            coupon_type=CouponType.CATEGORY,
            target_category=Category.BOOKS,
            percent=10,
        ),
        FreeShippingCoupon(coupon_id="ship", coupon_type=CouponType.FREE_SHIPPING),
    ]

    result = price_order(order)

    assert result.applied_coupons == ["ship", "cat"]
    assert result.rejected_coupons == []


def test_price_order_with_step_three_rejection_and_step_five_free_shipping_rejection_rejected_coupons_field_preserves_chronological_order(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("30.00"),
                quantity=1,
            ),
        ]
    )
    order.customer.tier = CustomerTier.DIAMOND
    order.coupons = [
        CategoryCoupon(
            coupon_id="cat",
            coupon_type=CouponType.CATEGORY,
            target_category=Category.BOOKS,
            percent=10,
        ),
        FreeShippingCoupon(coupon_id="ship", coupon_type=CouponType.FREE_SHIPPING),
    ]

    result = price_order(order)

    assert result.applied_coupons == []
    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="cat", reason=RejectionReason.CATEGORY_NOT_ELIGIBLE),
        RejectedCoupon(coupon_id="ship", reason=RejectionReason.SHIPPING_FREE_REDUNDANT),
    ]


def test_price_order_with_coupon_discount_shipping_cost_and_payment_adjustment_present_discount_applied_field_excludes_shipping_and_payment_adjustment(make_order):
    order = make_order(
        cart=[
            CartItem(
                product_id="p1",
                category=Category.CLOTHING,
                unit_price=Decimal("100.00"),
                quantity=1,
            ),
        ]
    )
    order.coupons = [
        FixedValueCoupon(
            coupon_id="fv",
            coupon_type=CouponType.FIXED_VALUE,
            amount=Decimal("20.00"),
            min_subtotal=Decimal("0.00"),
        ),
    ]
    order.payment_method = PaymentMethod(method_type=PaymentMethodType.PIX, installments=1)

    result = price_order(order)

    assert result.shipping_applied == Decimal("10.00")
    assert result.payment_adjustment == Decimal("-4.50")
    assert result.discount_applied == Decimal("20.00")


def test_price_order_with_diamond_customer_three_coupons_and_points_redemption_produces_master_integration_scenario_output(make_order):
    order = make_order(
        cart=[
            CartItem(product_id="p1", category=Category.ELECTRONICS, unit_price=Decimal("50.00"), quantity=1),
            CartItem(product_id="p2", category=Category.BOOKS, unit_price=Decimal("40.00"), quantity=1),
            CartItem(product_id="p3", category=Category.CLOTHING, unit_price=Decimal("60.00"), quantity=2),
            CartItem(product_id="p4", category=Category.FOOD, unit_price=Decimal("40.00"), quantity=1),
        ]
    )
    order.customer.tier = CustomerTier.DIAMOND
    order.customer.points_balance = 5000
    order.customer.is_first_purchase = False
    order.customer.has_open_order = True
    order.coupons = [
        PercentageCoupon(
            coupon_id="promo30",
            coupon_type=CouponType.PERCENTAGE,
            percent=30,
            max_abatement=Decimal("50.00"),
        ),
        FixedValueCoupon(
            coupon_id="fixed20",
            coupon_type=CouponType.FIXED_VALUE,
            amount=Decimal("20.00"),
            min_subtotal=Decimal("40.00"),
        ),
        FreeShippingCoupon(coupon_id="freeship", coupon_type=CouponType.FREE_SHIPPING),
    ]
    order.points_to_redeem = 1500
    order.payment_method = PaymentMethod(method_type=PaymentMethodType.PIX, installments=1)
    order.delivery_context.delivery_cep = "40000-000"

    result = price_order(order)

    assert result.final_total == Decimal("175.75")
    assert result.gross_subtotal == Decimal("250.00")
    assert result.discount_applied == Decimal("65.00")
    assert result.shipping_applied == Decimal("0.00")
    assert result.payment_adjustment == Decimal("-9.25")
    assert result.points_redeemed == 1500
    assert result.points_earned == 0
    assert result.applied_coupons == ["promo30"]
    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="fixed20", reason=RejectionReason.DIAMOND_EXCLUSIVITY),
        RejectedCoupon(coupon_id="freeship", reason=RejectionReason.SHIPPING_FREE_REDUNDANT),
    ]
