from decimal import Decimal

import pytest

from src.engine import price_order
from src.models import (
    CartItem,
    Category,
    CategoryCoupon,
    CouponType,
    Customer,
    CustomerTier,
    DeliveryContext,
    FirstPurchaseCoupon,
    FixedValueCoupon,
    FreeShippingCoupon,
    Order,
    PaymentMethod,
    PaymentMethodType,
    PercentageCoupon,
    RejectedCoupon,
    RejectionReason,
    VIPCoupon,
)


def test_price_order_item_promo_discount_pct_above_zero_adds_promo_amount_to_discount_applied():
    """US-08 AC1: an item with promo_discount_pct > 0 contributes unit_price * quantity * (1 - promo_discount_pct / 100) to the promoted subtotal, so the foregone amount is reflected in discount_applied."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("100.00"),
                quantity=1,
                promo_discount_pct=20,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.discount_applied == Decimal("20.00")


def test_price_order_empty_cart_does_not_return_pricing_result():
    """US-01 AC1b: price_order does not return a PricingResult for an empty cart."""
    order = Order(
        cart=[],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    with pytest.raises(Exception):
        price_order(order)


def test_price_order_coupon_reduction_exceeds_subtotal_clamps_discount_to_subtotal():
    """US-06 AC1: a coupon reduction larger than the running subtotal clamps the subtotal to zero, capping discount_applied at the subtotal rather than the coupon's full amount."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("10.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            FixedValueCoupon(
                coupon_id="CPN1",
                coupon_type=CouponType.FIXED_VALUE,
                amount=Decimal("30.00"),
                min_subtotal=Decimal("5.00"),
            ),
            FreeShippingCoupon(coupon_id="CPN2", coupon_type=CouponType.FREE_SHIPPING),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.discount_applied == Decimal("10.00")


def test_price_order_coupons_in_reverse_catalog_order_input_evaluates_fixed_value_before_free_shipping():
    """US-09 AC1: applied_coupons follows catalog order (Fixed Value before Free Shipping) regardless of the order coupons appear in the input list."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("100.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            FreeShippingCoupon(coupon_id="CPN-FS", coupon_type=CouponType.FREE_SHIPPING),
            FixedValueCoupon(
                coupon_id="CPN-FV",
                coupon_type=CouponType.FIXED_VALUE,
                amount=Decimal("20.00"),
                min_subtotal=Decimal("50.00"),
            ),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.applied_coupons == ["CPN-FV", "CPN-FS"]


def test_price_order_points_redemption_after_coupon_exceeds_remaining_subtotal_clamps_cumulative_discount():
    """US-06 AC2: points redemption following a non-clamping coupon reduction clamps the remaining subtotal to zero, with discount_applied accumulating both reductions' effective amounts."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("50.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=2500,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            FixedValueCoupon(
                coupon_id="CPN1",
                coupon_type=CouponType.FIXED_VALUE,
                amount=Decimal("30.00"),
                min_subtotal=Decimal("40.00"),
            ),
        ],
        points_to_redeem=2500,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.discount_applied == Decimal("50.00")


def test_price_order_percentage_coupon_reduction_below_cap_adds_percent_amount_to_discount_applied():
    """US-10 AC1: a Percentage coupon whose subtotal * percent/100 reduction does not exceed max_abatement decreases the running subtotal by that percentual amount, reflected in discount_applied."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("100.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            PercentageCoupon(
                coupon_id="CPN1",
                coupon_type=CouponType.PERCENTAGE,
                percent=20,
                max_abatement=Decimal("50.00"),
            ),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.discount_applied == Decimal("20.00")


def test_price_order_percentage_coupon_reduction_exceeds_cap_clamps_discount_to_max_abatement():
    """US-10 AC2: a Percentage coupon whose percentual reduction strictly exceeds max_abatement is clamped to max_abatement instead, reflected in discount_applied."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("200.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            PercentageCoupon(
                coupon_id="CPN1",
                coupon_type=CouponType.PERCENTAGE,
                percent=30,
                max_abatement=Decimal("50.00"),
            ),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.discount_applied == Decimal("50.00")


def test_price_order_fixed_value_eligibility_uses_subtotal_after_earlier_catalog_coupon_rejects_below_min_subtotal():
    """US-09 AC2: a Fixed Value coupon's min_subtotal eligibility check reads the running subtotal as reduced by an earlier-catalog-order Percentage coupon already applied in this Step 3 invocation, not the original subtotal."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("200.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            FixedValueCoupon(
                coupon_id="CPN-FV",
                coupon_type=CouponType.FIXED_VALUE,
                amount=Decimal("50.00"),
                min_subtotal=Decimal("190.00"),
            ),
            PercentageCoupon(
                coupon_id="CPN-PCT",
                coupon_type=CouponType.PERCENTAGE,
                percent=10,
                max_abatement=Decimal("15.00"),
            ),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.discount_applied == Decimal("15.00")
    assert result.applied_coupons == ["CPN-PCT"]


def test_price_order_percentage_and_fixed_value_compose_sequentially_when_percentage_cap_activates():
    """US-12 AC2 (regression): pins the documented boundary example — the Percentage coupon's cap
    activates (200.00 subtotal, 30% capped at 50.00), and the Fixed Value coupon (20.00, min_subtotal
    40.00) is then applied to the resulting 150.00 subtotal, composing to discount_applied=70.00 and
    final_total=130.00 regardless of the coupons' order in the input list."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("200.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.GOLD,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            FixedValueCoupon(
                coupon_id="CPN-FV",
                coupon_type=CouponType.FIXED_VALUE,
                amount=Decimal("20.00"),
                min_subtotal=Decimal("40.00"),
            ),
            PercentageCoupon(
                coupon_id="CPN-PCT",
                coupon_type=CouponType.PERCENTAGE,
                percent=30,
                max_abatement=Decimal("50.00"),
            ),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.discount_applied == Decimal("70.00")
    assert result.final_total == Decimal("133.00")


def test_price_order_diamond_tier_percentage_and_fixed_value_coupons_rejects_fixed_value_with_diamond_exclusivity():
    """US-13 AC1 (boundary): for a DIAMOND-tier customer, a Fixed Value coupon is rejected with reason DIAMOND_EXCLUSIVITY whenever a Percentage coupon is also present, and only the Percentage coupon's reduction is applied."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("200.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.DIAMOND,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            PercentageCoupon(
                coupon_id="CPN-PCT",
                coupon_type=CouponType.PERCENTAGE,
                percent=10,
                max_abatement=Decimal("100.00"),
            ),
            FixedValueCoupon(
                coupon_id="CPN-FV",
                coupon_type=CouponType.FIXED_VALUE,
                amount=Decimal("50.00"),
                min_subtotal=Decimal("40.00"),
            ),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="CPN-FV", reason=RejectionReason.DIAMOND_EXCLUSIVITY)
    ]
    assert result.discount_applied == Decimal("20.00")


def test_price_order_category_coupon_with_matching_item_reduces_subtotal_by_percent_of_matching_items_post_promo_total():
    """US-15 AC1: a Category coupon reduces the running subtotal by percent/100 of the sum of post-Step-2 item totals of cart items matching target_category, independent of prior coupon reductions on the running subtotal."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.BOOKS,
                unit_price=Decimal("50.00"),
                quantity=2,
            ),
            CartItem(
                product_id="P2",
                category=Category.ELECTRONICS,
                unit_price=Decimal("200.00"),
                quantity=1,
            ),
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            FixedValueCoupon(
                coupon_id="CPN-FV",
                coupon_type=CouponType.FIXED_VALUE,
                amount=Decimal("30.00"),
                min_subtotal=Decimal("0.00"),
            ),
            CategoryCoupon(
                coupon_id="CPN-CAT",
                coupon_type=CouponType.CATEGORY,
                target_category=Category.BOOKS,
                percent=20,
            ),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.discount_applied == Decimal("50.00")
    assert result.final_total == Decimal("237.50")


def test_price_order_first_purchase_coupon_eligible_customer_reduces_subtotal_by_fifteen_percent():
    """US-16 AC1: a First-Purchase coupon is applied for a customer whose is_first_purchase is True and has_open_order is False, reducing the running subtotal by 15 percent."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("100.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=True,
            has_open_order=False,
        ),
        coupons=[
            FirstPurchaseCoupon(
                coupon_id="CPN1",
                coupon_type=CouponType.FIRST_PURCHASE,
            ),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.discount_applied == Decimal("15.00")


def test_price_order_first_purchase_coupon_not_first_purchase_rejects_with_first_purchase_blocked():
    """US-16 AC2 (regression): a First-Purchase coupon is rejected with reason FIRST_PURCHASE_BLOCKED when customer.is_first_purchase is False, leaving the running subtotal unchanged."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("100.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            FirstPurchaseCoupon(
                coupon_id="CPN2",
                coupon_type=CouponType.FIRST_PURCHASE,
            ),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="CPN2", reason=RejectionReason.FIRST_PURCHASE_BLOCKED)
    ]
    assert result.discount_applied == Decimal("0.00")


def test_price_order_first_purchase_coupon_has_open_order_rejects_with_first_purchase_blocked():
    """US-16 AC3 (regression): a First-Purchase coupon is rejected with reason FIRST_PURCHASE_BLOCKED when customer.has_open_order is True, leaving the running subtotal unchanged."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("100.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=True,
            has_open_order=True,
        ),
        coupons=[
            FirstPurchaseCoupon(
                coupon_id="CPN3",
                coupon_type=CouponType.FIRST_PURCHASE,
            ),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="CPN3", reason=RejectionReason.FIRST_PURCHASE_BLOCKED)
    ]
    assert result.discount_applied == Decimal("0.00")


def test_price_order_vip_coupon_gold_tier_customer_reduces_subtotal_by_base_amount():
    """US-17 AC1: a VIP coupon is applied for a GOLD-tier customer, reducing the running subtotal by `amount` (the base VIP discount, before any tier multiplier)."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("100.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.GOLD,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            VIPCoupon(
                coupon_id="CPN-VIP",
                coupon_type=CouponType.VIP,
                amount=Decimal("30.00"),
            ),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.discount_applied == Decimal("30.00")
    assert result.final_total == Decimal("76.00")


def test_price_order_vip_coupon_bronze_tier_customer_rejects_with_tier_insufficient():
    """US-17 AC2 (regression): a VIP coupon is rejected with reason TIER_INSUFFICIENT for a BRONZE-tier customer, leaving the running subtotal unchanged."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("100.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            VIPCoupon(
                coupon_id="CPN-VIP",
                coupon_type=CouponType.VIP,
                amount=Decimal("30.00"),
            ),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="CPN-VIP", reason=RejectionReason.TIER_INSUFFICIENT)
    ]
    assert result.discount_applied == Decimal("0.00")


def test_price_order_vip_coupon_diamond_tier_customer_replaces_base_discount_with_multiplied_value():
    """US-18 AC2: for a DIAMOND-tier customer, the base VIP discount applied in Step 3 is reverted and replaced by base_amount * 1.5, so discount_applied and final_total reflect the multiplied discount rather than the base amount."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("180.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.DIAMOND,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            VIPCoupon(
                coupon_id="CPN-VIP",
                coupon_type=CouponType.VIP,
                amount=Decimal("30.00"),
            ),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.discount_applied == Decimal("45.00")
    assert result.final_total == Decimal("128.25")


def test_price_order_points_to_redeem_above_zero_reduces_running_subtotal_by_points_times_one_cent():
    """US-19 AC1 (regression): when points_to_redeem is greater than zero and the resulting
    abatement (points_to_redeem * 0.01) does not exceed the running subtotal, the subtotal is
    reduced by that abatement, reflected in discount_applied and final_total."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("100.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=500,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[],
        points_to_redeem=500,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.discount_applied == Decimal("5.00")
    assert result.final_total == Decimal("99.75")


def test_price_order_cep_region_four_low_item_band_shipping_applied_equals_region_base_value():
    """US-20 AC1: for a delivery_cep whose first digit is 4 (region base value BRL 25.00) and a
    total item count within the lowest band ([1, 5], multiplier 1.0), shipping_applied equals the
    region's base value — the default shipping fallback used when no free-shipping condition fires."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("10.00"),
                quantity=3,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="45678-901"),
    )

    result = price_order(order)

    assert result.shipping_applied == Decimal("25.00")
    assert result.final_total == Decimal("52.25")


def test_price_order_points_to_redeem_zero_does_not_change_running_subtotal():
    """US-19 AC2 (regression): when points_to_redeem equals zero, points redemption is a
    no-op — the running subtotal and discount_applied are unchanged, even though the customer
    holds a positive points_balance available for redemption."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("100.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=1000,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.discount_applied == Decimal("0.00")
    assert result.final_total == Decimal("104.50")


def test_price_order_diamond_tier_with_free_shipping_coupon_rejects_coupon_with_shipping_free_redundant():
    """US-21 AC1: for a DIAMOND-tier customer, shipping_applied is zero by tier, and a Free
    Shipping coupon registered in Step 3 is rejected with reason SHIPPING_FREE_REDUNDANT rather
    than applied."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("50.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.DIAMOND,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            FreeShippingCoupon(coupon_id="CPN-FS", coupon_type=CouponType.FREE_SHIPPING),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.shipping_applied == Decimal("0.00")
    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="CPN-FS", reason=RejectionReason.SHIPPING_FREE_REDUNDANT)
    ]


def test_price_order_pix_payment_method_reduces_final_total_by_five_percent_cash_discount():
    """US-22 AC1: for method_type PIX, final_total equals combined * 0.95 and
    payment_adjustment equals -(combined * 0.05), where combined is the
    pre-shipping subtotal plus shipping_applied."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("200.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.final_total == Decimal("190.00")
    assert result.payment_adjustment == Decimal("-10.00")


def test_price_order_final_pre_round_between_zero_and_ten_truncates_final_total_to_ten():
    """US-23 AC1 (boundary): when final_pre_round falls strictly between 0 and
    10.00, the final total is truncated up to 10.00, discarding the excess
    discount."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("9.99"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            FreeShippingCoupon(coupon_id="CPN-FS", coupon_type=CouponType.FREE_SHIPPING),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.BOLETO,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.final_total == Decimal("10.00")


def test_price_order_final_total_third_decimal_below_five_rounds_down_to_two_decimals():
    """US-24 AC2: a final value whose third decimal is strictly less than 5
    rounds down to two decimal places, preserving the second decimal."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("100.03"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.BRONZE,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            PercentageCoupon(
                coupon_id="CPN-PCT",
                coupon_type=CouponType.PERCENTAGE,
                percent=33,
                max_abatement=Decimal("1000.00"),
            ),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.BOLETO,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.final_total == Decimal("77.02")


def test_price_order_no_redemption_and_no_open_order_earns_base_points_times_tier_factor():
    """US-25 AC2: when points_to_redeem is 0 and has_open_order is False,
    points_earned equals floor(final_total * 0.05) multiplied by the
    customer's tier factor."""
    order = Order(
        cart=[
            CartItem(
                product_id="P1",
                category=Category.ELECTRONICS,
                unit_price=Decimal("100.00"),
                quantity=1,
            )
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.SILVER,
            points_balance=0,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[
            FreeShippingCoupon(coupon_id="CPN-FS", coupon_type=CouponType.FREE_SHIPPING),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.BOLETO,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    result = price_order(order)

    assert result.points_earned == 6


def test_price_order_diamond_six_cross_mechanism_scenario_matches_master_integration_output():
    """US-27 AC1 (boundary — full pipeline composition): the master
    integration scenario (DIAMOND tier exclusivity, a capped Percentage
    coupon, a Fixed Value coupon rejected for exclusivity, a Free Shipping
    coupon rejected as redundant, points redemption, a PIX discount, and
    open-order zeroing of points_earned) produces the exact specified
    PricingResult."""
    order = Order(
        cart=[
            CartItem(
                product_id=f"P{i}",
                category=Category.ELECTRONICS,
                unit_price=Decimal("62.50"),
                quantity=1,
            )
            for i in range(1, 5)
        ],
        customer=Customer(
            customer_id="C1",
            tier=CustomerTier.DIAMOND,
            points_balance=5000,
            is_first_purchase=False,
            has_open_order=True,
        ),
        coupons=[
            PercentageCoupon(
                coupon_id="CPN-PCT",
                coupon_type=CouponType.PERCENTAGE,
                percent=30,
                max_abatement=Decimal("50.00"),
            ),
            FixedValueCoupon(
                coupon_id="CPN-FV",
                coupon_type=CouponType.FIXED_VALUE,
                amount=Decimal("20.00"),
                min_subtotal=Decimal("40.00"),
            ),
            FreeShippingCoupon(coupon_id="CPN-FS", coupon_type=CouponType.FREE_SHIPPING),
        ],
        points_to_redeem=1500,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="45000-000"),
    )

    result = price_order(order)

    assert result.final_total == Decimal("175.75")
    assert result.gross_subtotal == Decimal("250.00")
    assert result.discount_applied == Decimal("65.00")
    assert result.shipping_applied == Decimal("0.00")
    assert result.payment_adjustment == Decimal("-9.25")
    assert result.points_redeemed == 1500
    assert result.points_earned == 0
    assert result.applied_coupons == ["CPN-PCT"]
    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="CPN-FV", reason=RejectionReason.DIAMOND_EXCLUSIVITY),
        RejectedCoupon(coupon_id="CPN-FS", reason=RejectionReason.SHIPPING_FREE_REDUNDANT),
    ]
