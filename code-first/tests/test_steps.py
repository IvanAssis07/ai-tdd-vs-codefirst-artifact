from __future__ import annotations
from decimal import Decimal

import src.steps as steps
from src.models import (
    CartItem,
    Category,
    CategoryCoupon,
    Customer,
    CustomerTier,
    FirstPurchaseCoupon,
    FixedValueCoupon,
    FreeShippingCoupon,
    PaymentMethod,
    PaymentMethodType,
    PercentageCoupon,
    RejectedCoupon,
    RejectionReason,
    VIPCoupon,
    CouponType,
)
from src.steps import (
    apply_coupons,
    apply_item_promotions,
    apply_points_redemption,
    apply_vip_tier_multiplier,
    check_coupon_eligibility,
    compute_gross_subtotal,
    compute_payment_adjustment,
    compute_shipping,
    finalize_order,
)


def _customer(**overrides):
    defaults = dict(
        customer_id="cust-1",
        tier=CustomerTier.BRONZE,
        points_balance=0,
        is_first_purchase=False,
        has_open_order=False,
    )
    defaults.update(overrides)
    return Customer(**defaults)


def _cart():
    return [
        CartItem(
            product_id="p1",
            category=Category.BOOKS,
            unit_price=Decimal("20.00"),
            quantity=1,
        ),
    ]


def test_apply_coupons_with_fixed_value_amount_exceeding_subtotal_clamps_discounted_subtotal_to_zero():
    coupon = FixedValueCoupon(
        coupon_id="c1",
        coupon_type=CouponType.FIXED_VALUE,
        amount=Decimal("30.00"),
        min_subtotal=Decimal("0.00"),
    )

    result = apply_coupons([coupon], Decimal("20.00"), _customer(), _cart())

    assert result.discounted_subtotal == Decimal("0.00")


def test_apply_coupons_with_fixed_value_amount_exceeding_subtotal_caps_effective_discount_at_subtotal():
    coupon = FixedValueCoupon(
        coupon_id="c1",
        coupon_type=CouponType.FIXED_VALUE,
        amount=Decimal("30.00"),
        min_subtotal=Decimal("0.00"),
    )

    result = apply_coupons([coupon], Decimal("20.00"), _customer(), _cart())
    effective_discount = Decimal("20.00") - result.discounted_subtotal

    assert effective_discount == Decimal("20.00")


def test_apply_points_redemption_with_points_greater_than_zero_reduces_subtotal_by_one_cent_per_point():
    result = apply_points_redemption(Decimal("100.00"), 250)

    assert result == Decimal("97.50")


def test_apply_points_redemption_with_zero_points_is_noop_and_leaves_subtotal_unchanged():
    result = apply_points_redemption(Decimal("100.00"), 0)

    assert result == Decimal("100.00")


def test_apply_points_redemption_with_reduction_exceeding_subtotal_clamps_to_zero():
    result = apply_points_redemption(Decimal("20.00"), 2500)

    assert result == Decimal("0.00")


def test_apply_points_redemption_after_coupon_clamp_operates_on_clamped_zero_not_negative():
    coupon = FixedValueCoupon(
        coupon_id="c1",
        coupon_type=CouponType.FIXED_VALUE,
        amount=Decimal("30.00"),
        min_subtotal=Decimal("0.00"),
    )
    coupon_result = apply_coupons([coupon], Decimal("20.00"), _customer(), _cart())

    result = apply_points_redemption(coupon_result.discounted_subtotal, 500)

    assert result == Decimal("0.00")


def test_compute_gross_subtotal_with_multiple_cart_items_returns_sum_of_unit_price_times_quantity():
    cart = [
        CartItem(
            product_id="p1",
            category=Category.ELECTRONICS,
            unit_price=Decimal("10.00"),
            quantity=2,
        ),
        CartItem(
            product_id="p2",
            category=Category.BOOKS,
            unit_price=Decimal("5.50"),
            quantity=3,
        ),
        CartItem(
            product_id="p3",
            category=Category.FOOD,
            unit_price=Decimal("100.00"),
            quantity=1,
        ),
    ]

    result = compute_gross_subtotal(cart)

    assert result == Decimal("136.50")


def test_apply_item_promotions_with_positive_discount_percentage_reduces_contribution_by_percentage():
    cart = [
        CartItem(
            product_id="p1",
            category=Category.ELECTRONICS,
            unit_price=Decimal("50.00"),
            quantity=2,
            promo_discount_pct=20,
        ),
    ]

    result = apply_item_promotions(cart)

    assert result == Decimal("80.00")


def test_apply_item_promotions_with_discount_absent_or_zero_leaves_contribution_unreduced():
    cart = [
        CartItem(
            product_id="p1",
            category=Category.ELECTRONICS,
            unit_price=Decimal("15.00"),
            quantity=2,
        ),
        CartItem(
            product_id="p2",
            category=Category.BOOKS,
            unit_price=Decimal("9.99"),
            quantity=1,
            promo_discount_pct=0,
        ),
    ]

    result = apply_item_promotions(cart)

    assert result == Decimal("39.99")


def test_apply_item_promotions_with_mixed_promoted_and_unpromoted_items_sums_individual_contributions():
    cart = [
        CartItem(
            product_id="p1",
            category=Category.ELECTRONICS,
            unit_price=Decimal("100.00"),
            quantity=1,
            promo_discount_pct=10,
        ),
        CartItem(
            product_id="p2",
            category=Category.BOOKS,
            unit_price=Decimal("50.00"),
            quantity=2,
        ),
        CartItem(
            product_id="p3",
            category=Category.CLOTHING,
            unit_price=Decimal("20.00"),
            quantity=1,
            promo_discount_pct=25,
        ),
    ]

    result = apply_item_promotions(cart)

    assert result == Decimal("205.00")


def test_apply_coupons_with_scrambled_input_order_evaluates_in_fixed_catalog_order(monkeypatch):
    evaluation_order = []

    def fake_eligibility(coupon, subtotal, customer, cart, applied_coupon_types):
        evaluation_order.append(coupon.coupon_type)
        return None

    def fake_effect(coupon, subtotal, cart):
        return Decimal("0.00")

    monkeypatch.setattr(steps, "check_coupon_eligibility", fake_eligibility)
    monkeypatch.setattr(steps, "compute_coupon_effect", fake_effect)

    coupons = [
        VIPCoupon(coupon_id="vip", coupon_type=CouponType.VIP, amount=Decimal("5.00")),
        FirstPurchaseCoupon(coupon_id="fp", coupon_type=CouponType.FIRST_PURCHASE),
        CategoryCoupon(
            coupon_id="cat",
            coupon_type=CouponType.CATEGORY,
            target_category=Category.BOOKS,
            percent=10,
        ),
        FreeShippingCoupon(coupon_id="ship", coupon_type=CouponType.FREE_SHIPPING),
        FixedValueCoupon(
            coupon_id="fixed",
            coupon_type=CouponType.FIXED_VALUE,
            amount=Decimal("5.00"),
            min_subtotal=Decimal("0.00"),
        ),
        PercentageCoupon(
            coupon_id="pct",
            coupon_type=CouponType.PERCENTAGE,
            percent=10,
            max_abatement=Decimal("100.00"),
        ),
    ]

    result = apply_coupons(coupons, Decimal("100.00"), _customer(), _cart())

    assert evaluation_order == [
        CouponType.PERCENTAGE,
        CouponType.FIXED_VALUE,
        CouponType.FREE_SHIPPING,
        CouponType.CATEGORY,
        CouponType.FIRST_PURCHASE,
        CouponType.VIP,
    ]
    assert result.applied_coupons == ["pct", "fixed", "ship", "cat", "fp", "vip"]


def test_apply_coupons_with_multiple_coupon_types_passes_cumulative_subtotal_to_each_evaluation(monkeypatch):
    seen_subtotals = []

    def fake_eligibility(coupon, subtotal, customer, cart, applied_coupon_types):
        return None

    def fake_effect(coupon, subtotal, cart):
        seen_subtotals.append(subtotal)
        return Decimal("10.00")

    monkeypatch.setattr(steps, "check_coupon_eligibility", fake_eligibility)
    monkeypatch.setattr(steps, "compute_coupon_effect", fake_effect)

    coupons = [
        VIPCoupon(coupon_id="vip", coupon_type=CouponType.VIP, amount=Decimal("5.00")),
        FreeShippingCoupon(coupon_id="ship", coupon_type=CouponType.FREE_SHIPPING),
        PercentageCoupon(
            coupon_id="pct",
            coupon_type=CouponType.PERCENTAGE,
            percent=10,
            max_abatement=Decimal("100.00"),
        ),
    ]

    result = apply_coupons(coupons, Decimal("100.00"), _customer(), _cart())

    assert seen_subtotals == [Decimal("100.00"), Decimal("90.00"), Decimal("80.00")]
    assert result.discounted_subtotal == Decimal("70.00")


def test_apply_coupons_with_percentage_coupon_below_cap_reduces_subtotal_by_percentual_amount():
    coupon = PercentageCoupon(
        coupon_id="pct",
        coupon_type=CouponType.PERCENTAGE,
        percent=20,
        max_abatement=Decimal("50.00"),
    )

    result = apply_coupons([coupon], Decimal("100.00"), _customer(), _cart())

    assert result.discounted_subtotal == Decimal("80.00")
    assert result.applied_coupons == ["pct"]


def test_apply_coupons_with_percentage_coupon_reduction_exceeding_cap_caps_reduction_at_max_abatement():
    coupon = PercentageCoupon(
        coupon_id="pct",
        coupon_type=CouponType.PERCENTAGE,
        percent=30,
        max_abatement=Decimal("50.00"),
    )

    result = apply_coupons([coupon], Decimal("200.00"), _customer(), _cart())

    assert result.discounted_subtotal == Decimal("150.00")
    assert result.applied_coupons == ["pct"]


def test_check_coupon_eligibility_with_percentage_coupon_on_any_subtotal_or_tier_returns_no_rejection():
    coupon = PercentageCoupon(
        coupon_id="pct",
        coupon_type=CouponType.PERCENTAGE,
        percent=20,
        max_abatement=Decimal("50.00"),
    )

    result = check_coupon_eligibility(
        coupon,
        Decimal("0.00"),
        _customer(tier=CustomerTier.DIAMOND),
        _cart(),
        [],
    )

    assert result is None


def test_check_coupon_eligibility_with_fixed_value_subtotal_equal_to_minimum_returns_no_rejection():
    coupon = FixedValueCoupon(
        coupon_id="c1",
        coupon_type=CouponType.FIXED_VALUE,
        amount=Decimal("10.00"),
        min_subtotal=Decimal("50.00"),
    )

    result = check_coupon_eligibility(
        coupon,
        Decimal("50.00"),
        _customer(),
        _cart(),
        [],
    )

    assert result is None


def test_check_coupon_eligibility_with_fixed_value_subtotal_below_minimum_returns_minimum_order_not_met():
    coupon = FixedValueCoupon(
        coupon_id="c1",
        coupon_type=CouponType.FIXED_VALUE,
        amount=Decimal("10.00"),
        min_subtotal=Decimal("50.00"),
    )

    result = check_coupon_eligibility(
        coupon,
        Decimal("49.99"),
        _customer(),
        _cart(),
        [],
    )

    assert result == RejectionReason.MINIMUM_ORDER_NOT_MET


def test_apply_coupons_with_fixed_value_subtotal_meeting_minimum_reduces_subtotal_by_amount():
    coupon = FixedValueCoupon(
        coupon_id="c1",
        coupon_type=CouponType.FIXED_VALUE,
        amount=Decimal("15.00"),
        min_subtotal=Decimal("50.00"),
    )

    result = apply_coupons([coupon], Decimal("80.00"), _customer(), _cart())

    assert result.discounted_subtotal == Decimal("65.00")
    assert result.applied_coupons == ["c1"]


def test_apply_coupons_with_fixed_value_subtotal_below_minimum_leaves_subtotal_unchanged_and_records_rejection():
    coupon = FixedValueCoupon(
        coupon_id="c1",
        coupon_type=CouponType.FIXED_VALUE,
        amount=Decimal("15.00"),
        min_subtotal=Decimal("50.00"),
    )

    result = apply_coupons([coupon], Decimal("40.00"), _customer(), _cart())

    assert result.discounted_subtotal == Decimal("40.00")
    assert result.applied_coupons == []
    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="c1", reason=RejectionReason.MINIMUM_ORDER_NOT_MET)
    ]


def test_apply_coupons_with_percentage_and_fixed_value_coupons_present_applies_percentage_reduction_before_fixed_value_reduction():
    percentage_coupon = PercentageCoupon(
        coupon_id="pct",
        coupon_type=CouponType.PERCENTAGE,
        percent=10,
        max_abatement=Decimal("50.00"),
    )
    fixed_value_coupon = FixedValueCoupon(
        coupon_id="fv",
        coupon_type=CouponType.FIXED_VALUE,
        amount=Decimal("15.00"),
        min_subtotal=Decimal("50.00"),
    )

    result = apply_coupons(
        [fixed_value_coupon, percentage_coupon],
        Decimal("100.00"),
        _customer(tier=CustomerTier.SILVER),
        _cart(),
    )

    assert result.discounted_subtotal == Decimal("75.00")
    assert result.applied_coupons == ["pct", "fv"]
    assert result.rejected_coupons == []


def test_apply_coupons_with_percentage_cap_active_applies_fixed_value_to_post_cap_running_subtotal(monkeypatch):
    original_eligibility = steps.check_coupon_eligibility
    seen_subtotals = []

    def spy_eligibility(coupon, subtotal, customer, cart, applied_coupon_types):
        seen_subtotals.append(subtotal)
        return original_eligibility(coupon, subtotal, customer, cart, applied_coupon_types)

    monkeypatch.setattr(steps, "check_coupon_eligibility", spy_eligibility)

    percentage_coupon = PercentageCoupon(
        coupon_id="pct",
        coupon_type=CouponType.PERCENTAGE,
        percent=30,
        max_abatement=Decimal("50.00"),
    )
    fixed_value_coupon = FixedValueCoupon(
        coupon_id="fv",
        coupon_type=CouponType.FIXED_VALUE,
        amount=Decimal("20.00"),
        min_subtotal=Decimal("40.00"),
    )

    result = apply_coupons(
        [percentage_coupon, fixed_value_coupon],
        Decimal("200.00"),
        _customer(tier=CustomerTier.GOLD),
        _cart(),
    )

    assert seen_subtotals == [Decimal("200.00"), Decimal("150.00")]
    assert result.discounted_subtotal == Decimal("130.00")
    assert result.applied_coupons == ["pct", "fv"]


def test_apply_coupons_with_diamond_tier_and_both_percentage_and_fixed_value_present_applies_percentage_and_rejects_fixed_value_with_diamond_exclusivity():
    percentage_coupon = PercentageCoupon(
        coupon_id="pct",
        coupon_type=CouponType.PERCENTAGE,
        percent=10,
        max_abatement=Decimal("100.00"),
    )
    fixed_value_coupon = FixedValueCoupon(
        coupon_id="fv",
        coupon_type=CouponType.FIXED_VALUE,
        amount=Decimal("50.00"),
        min_subtotal=Decimal("40.00"),
    )

    result = apply_coupons(
        [percentage_coupon, fixed_value_coupon],
        Decimal("200.00"),
        _customer(tier=CustomerTier.DIAMOND),
        _cart(),
    )

    assert result.applied_coupons == ["pct"]
    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="fv", reason=RejectionReason.DIAMOND_EXCLUSIVITY)
    ]
    assert result.discounted_subtotal == Decimal("180.00")


def test_apply_coupons_with_non_diamond_tier_and_both_percentage_and_fixed_value_present_applies_both_coupons_without_exclusivity():
    percentage_coupon = PercentageCoupon(
        coupon_id="pct",
        coupon_type=CouponType.PERCENTAGE,
        percent=10,
        max_abatement=Decimal("100.00"),
    )
    fixed_value_coupon = FixedValueCoupon(
        coupon_id="fv",
        coupon_type=CouponType.FIXED_VALUE,
        amount=Decimal("50.00"),
        min_subtotal=Decimal("40.00"),
    )

    result = apply_coupons(
        [percentage_coupon, fixed_value_coupon],
        Decimal("200.00"),
        _customer(tier=CustomerTier.GOLD),
        _cart(),
    )

    assert result.applied_coupons == ["pct", "fv"]
    assert result.rejected_coupons == []
    assert result.discounted_subtotal == Decimal("130.00")


def test_check_coupon_eligibility_with_diamond_tier_and_percentage_already_applied_returns_diamond_exclusivity():
    coupon = FixedValueCoupon(
        coupon_id="fv",
        coupon_type=CouponType.FIXED_VALUE,
        amount=Decimal("50.00"),
        min_subtotal=Decimal("40.00"),
    )

    result = check_coupon_eligibility(
        coupon,
        Decimal("180.00"),
        _customer(tier=CustomerTier.DIAMOND),
        _cart(),
        [CouponType.PERCENTAGE],
    )

    assert result == RejectionReason.DIAMOND_EXCLUSIVITY


def test_check_coupon_eligibility_with_diamond_tier_and_percentage_not_applied_returns_no_rejection_when_minimum_met():
    coupon = FixedValueCoupon(
        coupon_id="fv",
        coupon_type=CouponType.FIXED_VALUE,
        amount=Decimal("50.00"),
        min_subtotal=Decimal("40.00"),
    )

    result = check_coupon_eligibility(
        coupon,
        Decimal("180.00"),
        _customer(tier=CustomerTier.DIAMOND),
        _cart(),
        [],
    )

    assert result is None


def test_check_coupon_eligibility_with_diamond_tier_and_fixed_value_below_minimum_and_percentage_applied_returns_diamond_exclusivity_not_minimum_order():
    coupon = FixedValueCoupon(
        coupon_id="fv",
        coupon_type=CouponType.FIXED_VALUE,
        amount=Decimal("50.00"),
        min_subtotal=Decimal("999.00"),
    )

    result = check_coupon_eligibility(
        coupon,
        Decimal("180.00"),
        _customer(tier=CustomerTier.DIAMOND),
        _cart(),
        [CouponType.PERCENTAGE],
    )

    assert result == RejectionReason.DIAMOND_EXCLUSIVITY


def test_apply_coupons_with_free_shipping_coupon_present_registers_presented_flag_without_altering_subtotal():
    coupon = FreeShippingCoupon(coupon_id="ship", coupon_type=CouponType.FREE_SHIPPING)

    result = apply_coupons([coupon], Decimal("100.00"), _customer(), _cart())

    assert result.free_shipping_flag is True
    assert result.discounted_subtotal == Decimal("100.00")


def test_apply_coupons_with_free_shipping_coupon_absent_leaves_presented_flag_unset():
    coupon = FixedValueCoupon(
        coupon_id="fv",
        coupon_type=CouponType.FIXED_VALUE,
        amount=Decimal("10.00"),
        min_subtotal=Decimal("0.00"),
    )

    result = apply_coupons([coupon], Decimal("100.00"), _customer(), _cart())

    assert result.free_shipping_flag is False


def test_check_coupon_eligibility_with_free_shipping_coupon_returns_no_rejection_regardless_of_tier_or_subtotal():
    coupon = FreeShippingCoupon(coupon_id="ship", coupon_type=CouponType.FREE_SHIPPING)

    result = check_coupon_eligibility(
        coupon,
        Decimal("0.00"),
        _customer(tier=CustomerTier.DIAMOND),
        _cart(),
        [],
    )

    assert result is None


def test_apply_coupons_with_category_coupon_and_matching_item_reduces_subtotal_by_percentage_of_matching_post_promo_total_independent_of_prior_reductions():
    cart = [
        CartItem(
            product_id="p1",
            category=Category.BOOKS,
            unit_price=Decimal("50.00"),
            quantity=2,
        ),
        CartItem(
            product_id="p2",
            category=Category.ELECTRONICS,
            unit_price=Decimal("200.00"),
            quantity=1,
        ),
    ]
    coupon = CategoryCoupon(
        coupon_id="cat",
        coupon_type=CouponType.CATEGORY,
        target_category=Category.BOOKS,
        percent=20,
    )

    result = apply_coupons([coupon], Decimal("270.00"), _customer(), cart)

    assert result.discounted_subtotal == Decimal("250.00")
    assert result.applied_coupons == ["cat"]


def test_apply_coupons_with_category_coupon_and_multiple_matching_items_uses_sum_of_post_promo_totals_as_base():
    cart = [
        CartItem(
            product_id="p1",
            category=Category.BOOKS,
            unit_price=Decimal("100.00"),
            quantity=1,
            promo_discount_pct=10,
        ),
        CartItem(
            product_id="p2",
            category=Category.BOOKS,
            unit_price=Decimal("50.00"),
            quantity=2,
        ),
        CartItem(
            product_id="p3",
            category=Category.ELECTRONICS,
            unit_price=Decimal("500.00"),
            quantity=1,
        ),
    ]
    coupon = CategoryCoupon(
        coupon_id="cat",
        coupon_type=CouponType.CATEGORY,
        target_category=Category.BOOKS,
        percent=10,
    )

    result = apply_coupons([coupon], Decimal("300.00"), _customer(), cart)

    assert result.discounted_subtotal == Decimal("281.00")
    assert result.applied_coupons == ["cat"]


def test_check_coupon_eligibility_with_category_coupon_and_matching_item_present_returns_no_rejection():
    coupon = CategoryCoupon(
        coupon_id="cat",
        coupon_type=CouponType.CATEGORY,
        target_category=Category.BOOKS,
        percent=20,
    )

    result = check_coupon_eligibility(
        coupon,
        Decimal("100.00"),
        _customer(),
        _cart(),
        [],
    )

    assert result is None


def test_check_coupon_eligibility_with_category_coupon_and_no_matching_item_returns_category_not_eligible():
    cart = [
        CartItem(
            product_id="p1",
            category=Category.ELECTRONICS,
            unit_price=Decimal("10.00"),
            quantity=1,
        ),
    ]
    coupon = CategoryCoupon(
        coupon_id="cat",
        coupon_type=CouponType.CATEGORY,
        target_category=Category.BOOKS,
        percent=20,
    )

    result = check_coupon_eligibility(
        coupon,
        Decimal("100.00"),
        _customer(),
        cart,
        [],
    )

    assert result == RejectionReason.CATEGORY_NOT_ELIGIBLE


def test_apply_coupons_with_category_coupon_and_no_matching_item_leaves_subtotal_unchanged_and_records_rejection():
    cart = [
        CartItem(
            product_id="p1",
            category=Category.ELECTRONICS,
            unit_price=Decimal("10.00"),
            quantity=1,
        ),
    ]
    coupon = CategoryCoupon(
        coupon_id="cat",
        coupon_type=CouponType.CATEGORY,
        target_category=Category.BOOKS,
        percent=20,
    )

    result = apply_coupons([coupon], Decimal("100.00"), _customer(), cart)

    assert result.discounted_subtotal == Decimal("100.00")
    assert result.applied_coupons == []
    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="cat", reason=RejectionReason.CATEGORY_NOT_ELIGIBLE)
    ]


def test_apply_coupons_with_first_purchase_coupon_and_eligible_customer_reduces_subtotal_by_fifteen_percent():
    coupon = FirstPurchaseCoupon(coupon_id="fp", coupon_type=CouponType.FIRST_PURCHASE)
    customer = _customer(is_first_purchase=True, has_open_order=False)

    result = apply_coupons([coupon], Decimal("200.00"), customer, _cart())

    assert result.discounted_subtotal == Decimal("170.00")
    assert result.applied_coupons == ["fp"]
    assert result.rejected_coupons == []


def test_apply_coupons_with_first_purchase_coupon_and_not_first_purchase_leaves_subtotal_unchanged_and_records_rejection():
    coupon = FirstPurchaseCoupon(coupon_id="fp", coupon_type=CouponType.FIRST_PURCHASE)
    customer = _customer(is_first_purchase=False, has_open_order=False)

    result = apply_coupons([coupon], Decimal("200.00"), customer, _cart())

    assert result.discounted_subtotal == Decimal("200.00")
    assert result.applied_coupons == []
    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="fp", reason=RejectionReason.FIRST_PURCHASE_BLOCKED)
    ]


def test_apply_coupons_with_first_purchase_coupon_and_open_order_present_leaves_subtotal_unchanged_and_records_rejection():
    coupon = FirstPurchaseCoupon(coupon_id="fp", coupon_type=CouponType.FIRST_PURCHASE)
    customer = _customer(is_first_purchase=True, has_open_order=True)

    result = apply_coupons([coupon], Decimal("200.00"), customer, _cart())

    assert result.discounted_subtotal == Decimal("200.00")
    assert result.applied_coupons == []
    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="fp", reason=RejectionReason.FIRST_PURCHASE_BLOCKED)
    ]


def test_check_coupon_eligibility_with_first_purchase_coupon_and_eligible_customer_returns_no_rejection():
    coupon = FirstPurchaseCoupon(coupon_id="fp", coupon_type=CouponType.FIRST_PURCHASE)
    customer = _customer(is_first_purchase=True, has_open_order=False)

    result = check_coupon_eligibility(
        coupon,
        Decimal("100.00"),
        customer,
        _cart(),
        [],
    )

    assert result is None


def test_check_coupon_eligibility_with_first_purchase_coupon_and_not_first_purchase_returns_first_purchase_blocked():
    coupon = FirstPurchaseCoupon(coupon_id="fp", coupon_type=CouponType.FIRST_PURCHASE)
    customer = _customer(is_first_purchase=False, has_open_order=False)

    result = check_coupon_eligibility(
        coupon,
        Decimal("100.00"),
        customer,
        _cart(),
        [],
    )

    assert result == RejectionReason.FIRST_PURCHASE_BLOCKED


def test_check_coupon_eligibility_with_first_purchase_coupon_and_open_order_present_returns_first_purchase_blocked():
    coupon = FirstPurchaseCoupon(coupon_id="fp", coupon_type=CouponType.FIRST_PURCHASE)
    customer = _customer(is_first_purchase=True, has_open_order=True)

    result = check_coupon_eligibility(
        coupon,
        Decimal("100.00"),
        customer,
        _cart(),
        [],
    )

    assert result == RejectionReason.FIRST_PURCHASE_BLOCKED


def test_check_coupon_eligibility_with_vip_coupon_and_gold_tier_returns_no_rejection():
    coupon = VIPCoupon(coupon_id="vip", coupon_type=CouponType.VIP, amount=Decimal("25.00"))

    result = check_coupon_eligibility(
        coupon,
        Decimal("100.00"),
        _customer(tier=CustomerTier.GOLD),
        _cart(),
        [],
    )

    assert result is None


def test_check_coupon_eligibility_with_vip_coupon_and_silver_tier_returns_tier_insufficient():
    coupon = VIPCoupon(coupon_id="vip", coupon_type=CouponType.VIP, amount=Decimal("25.00"))

    result = check_coupon_eligibility(
        coupon,
        Decimal("100.00"),
        _customer(tier=CustomerTier.SILVER),
        _cart(),
        [],
    )

    assert result == RejectionReason.TIER_INSUFFICIENT


def test_apply_coupons_with_vip_coupon_and_gold_tier_reduces_subtotal_by_amount():
    coupon = VIPCoupon(coupon_id="vip", coupon_type=CouponType.VIP, amount=Decimal("25.00"))

    result = apply_coupons(
        [coupon], Decimal("100.00"), _customer(tier=CustomerTier.GOLD), _cart(),
    )

    assert result.discounted_subtotal == Decimal("75.00")
    assert result.applied_coupons == ["vip"]
    assert result.rejected_coupons == []


def test_apply_coupons_with_vip_coupon_and_silver_tier_leaves_subtotal_unchanged_and_records_rejection():
    coupon = VIPCoupon(coupon_id="vip", coupon_type=CouponType.VIP, amount=Decimal("25.00"))

    result = apply_coupons(
        [coupon], Decimal("100.00"), _customer(tier=CustomerTier.SILVER), _cart(),
    )

    assert result.discounted_subtotal == Decimal("100.00")
    assert result.applied_coupons == []
    assert result.rejected_coupons == [
        RejectedCoupon(coupon_id="vip", reason=RejectionReason.TIER_INSUFFICIENT)
    ]


def test_apply_vip_tier_multiplier_with_gold_tier_returns_subtotal_equivalent_to_step_three_value():
    result = apply_vip_tier_multiplier(
        Decimal("150.00"), Decimal("30.00"), CustomerTier.GOLD,
    )

    assert result == Decimal("150.00")


def test_apply_vip_tier_multiplier_with_diamond_tier_applies_one_point_five_multiplier_per_story_example():
    result = apply_vip_tier_multiplier(
        Decimal("150.00"), Decimal("30.00"), CustomerTier.DIAMOND,
    )

    assert result == Decimal("135.00")


def test_apply_coupons_with_free_shipping_and_percentage_coupons_present_applies_only_percentage_effect_to_subtotal():
    free_shipping_coupon = FreeShippingCoupon(coupon_id="ship", coupon_type=CouponType.FREE_SHIPPING)
    percentage_coupon = PercentageCoupon(
        coupon_id="pct",
        coupon_type=CouponType.PERCENTAGE,
        percent=20,
        max_abatement=Decimal("100.00"),
    )

    result = apply_coupons(
        [free_shipping_coupon, percentage_coupon],
        Decimal("100.00"),
        _customer(),
        _cart(),
    )

    assert result.free_shipping_flag is True
    assert result.discounted_subtotal == Decimal("80.00")


def _shipping(delivery_cep, total_items):
    return compute_shipping(
        Decimal("0.00"),
        delivery_cep,
        total_items,
        CustomerTier.BRONZE,
        False,
    )


def test_compute_shipping_with_region_digit_one_at_upper_band_boundary_returns_base_ten():
    result = _shipping("10000-000", 1)

    assert result == Decimal("10.00")


def test_compute_shipping_with_region_digit_two_at_lower_band_boundary_returns_base_fifteen():
    result = _shipping("20000-000", 1)

    assert result == Decimal("15.00")


def test_compute_shipping_with_region_digit_four_returns_base_twenty_five():
    result = _shipping("40000-000", 1)

    assert result == Decimal("25.00")


def test_compute_shipping_with_region_digit_six_returns_base_thirty_five():
    result = _shipping("60000-000", 1)

    assert result == Decimal("35.00")


def test_compute_shipping_with_region_digit_eight_returns_base_twenty():
    result = _shipping("80000-000", 1)

    assert result == Decimal("20.00")


def test_compute_shipping_with_total_items_at_five_uses_multiplier_one_point_zero_per_story_example():
    result = _shipping("20000-000", 5)

    assert result == Decimal("15.00")


def test_compute_shipping_with_total_items_at_fifteen_uses_multiplier_one_point_five_per_story_example():
    result = _shipping("20000-000", 15)

    assert result == Decimal("22.50")


def test_compute_shipping_with_total_items_at_sixteen_uses_multiplier_two_point_zero():
    result = _shipping("20000-000", 16)

    assert result == Decimal("30.00")


def test_compute_shipping_with_diamond_tier_and_subtotal_below_threshold_and_no_coupon_returns_zero():
    result = compute_shipping(
        Decimal("50.00"), "20000-000", 1, CustomerTier.DIAMOND, False,
    )

    assert result == Decimal("0.00")


def test_compute_shipping_with_non_diamond_tier_and_subtotal_at_threshold_boundary_returns_zero_per_story_example():
    result = compute_shipping(
        Decimal("200.00"), "20000-000", 1, CustomerTier.GOLD, False,
    )

    assert result == Decimal("0.00")


def test_compute_shipping_with_non_diamond_tier_and_subtotal_just_below_threshold_and_no_coupon_returns_default_shipping():
    result = compute_shipping(
        Decimal("199.99"), "20000-000", 1, CustomerTier.GOLD, False,
    )

    assert result == Decimal("15.00")


def test_compute_shipping_with_non_diamond_tier_and_subtotal_below_threshold_and_free_shipping_flag_returns_zero():
    result = compute_shipping(
        Decimal("50.00"), "20000-000", 1, CustomerTier.GOLD, True,
    )

    assert result == Decimal("0.00")


def test_compute_payment_adjustment_with_pix_method_reduces_combined_by_five_percent_cash_discount():
    payment_method = PaymentMethod(method_type=PaymentMethodType.PIX, installments=1)

    result = compute_payment_adjustment(Decimal("200.00"), payment_method)

    assert result.final_pre_round == Decimal("190.00")
    assert result.payment_adjustment == Decimal("-10.00")


def test_compute_payment_adjustment_with_boleto_method_applies_no_adjustment():
    payment_method = PaymentMethod(method_type=PaymentMethodType.BOLETO, installments=1)

    result = compute_payment_adjustment(Decimal("200.00"), payment_method)

    assert result.final_pre_round == Decimal("200.00")
    assert result.payment_adjustment == Decimal("0.00")


def test_compute_payment_adjustment_with_credit_card_at_six_installments_boundary_applies_no_adjustment_per_story_example():
    payment_method = PaymentMethod(method_type=PaymentMethodType.CREDIT_CARD, installments=6)

    result = compute_payment_adjustment(Decimal("200.00"), payment_method)

    assert result.final_pre_round == Decimal("200.00")
    assert result.payment_adjustment == Decimal("0.00")


def test_compute_payment_adjustment_with_credit_card_at_seven_installments_boundary_applies_two_percent_interest_per_story_example():
    payment_method = PaymentMethod(method_type=PaymentMethodType.CREDIT_CARD, installments=7)

    result = compute_payment_adjustment(Decimal("200.00"), payment_method)

    assert result.final_pre_round == Decimal("204.00")
    assert result.payment_adjustment == Decimal("4.00")


def test_finalize_order_with_final_pre_round_between_zero_and_ten_truncates_to_ten_per_story_example():
    result = finalize_order(Decimal("9.99"), _customer(), 0)

    assert result.final_total == Decimal("10.00")


def test_finalize_order_with_final_pre_round_at_zero_returns_zero_as_fully_complimented_order():
    result = finalize_order(Decimal("0.00"), _customer(), 0)

    assert result.final_total == Decimal("0.00")


def test_finalize_order_with_final_pre_round_at_ten_boundary_passes_through_unchanged_per_story_example():
    result = finalize_order(Decimal("10.00"), _customer(), 0)

    assert result.final_total == Decimal("10.00")


def test_finalize_order_with_final_pre_round_negative_clamps_to_zero_final_zero_floor():
    result = finalize_order(Decimal("-5.00"), _customer(), 0)

    assert result.final_total == Decimal("0.00")


def test_finalize_order_with_final_pre_round_at_one_decimal_place_passes_through_unchanged():
    result = finalize_order(Decimal("15.5"), _customer(), 0)

    assert result.final_total == Decimal("15.50")


def test_finalize_order_with_third_decimal_strictly_less_than_five_rounds_down():
    result = finalize_order(Decimal("12.343"), _customer(), 0)

    assert result.final_total == Decimal("12.34")


def test_finalize_order_with_third_decimal_strictly_greater_than_five_rounds_up():
    result = finalize_order(Decimal("12.347"), _customer(), 0)

    assert result.final_total == Decimal("12.35")


def test_finalize_order_with_exact_halfway_value_and_even_lower_neighbor_rounds_down_to_nearest_even_per_story_example():
    result = finalize_order(Decimal("12.125"), _customer(), 0)

    assert result.final_total == Decimal("12.12")


def test_finalize_order_with_exact_halfway_value_and_odd_lower_neighbor_rounds_up_to_nearest_even_per_story_example():
    result = finalize_order(Decimal("22.135"), _customer(), 0)

    assert result.final_total == Decimal("22.14")


def test_finalize_order_with_bronze_tier_and_no_redemption_and_no_open_order_applies_one_point_zero_tier_factor():
    customer = _customer(tier=CustomerTier.BRONZE, has_open_order=False)

    result = finalize_order(Decimal("200.00"), customer, 0)

    assert result.points_earned == 10


def test_finalize_order_with_silver_tier_and_no_redemption_and_no_open_order_applies_one_point_two_tier_factor():
    customer = _customer(tier=CustomerTier.SILVER, has_open_order=False)

    result = finalize_order(Decimal("200.00"), customer, 0)

    assert result.points_earned == 12


def test_finalize_order_with_gold_tier_and_no_redemption_and_no_open_order_applies_one_point_five_tier_factor():
    customer = _customer(tier=CustomerTier.GOLD, has_open_order=False)

    result = finalize_order(Decimal("200.00"), customer, 0)

    assert result.points_earned == 15


def test_finalize_order_with_diamond_tier_and_no_redemption_and_no_open_order_applies_two_point_zero_tier_factor_per_story_example():
    customer = _customer(tier=CustomerTier.DIAMOND, has_open_order=False)

    result = finalize_order(Decimal("100.00"), customer, 0)

    assert result.points_earned == 10


def test_finalize_order_with_points_redeemed_collapses_tier_factor_to_one_per_story_example():
    customer = _customer(tier=CustomerTier.DIAMOND, has_open_order=False)

    result = finalize_order(Decimal("100.00"), customer, 1)

    assert result.points_earned == 5


def test_finalize_order_with_base_points_calculation_truncates_non_integer_five_percent_value():
    customer = _customer(tier=CustomerTier.BRONZE, has_open_order=False)

    result = finalize_order(Decimal("99.99"), customer, 0)

    assert result.points_earned == 4


def test_finalize_order_with_open_order_forces_points_earned_to_zero_regardless_of_tier_and_redemption():
    customer = _customer(tier=CustomerTier.DIAMOND, has_open_order=True)

    result = finalize_order(Decimal("100.00"), customer, 0)

    assert result.points_earned == 0
