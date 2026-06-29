from __future__ import annotations
from decimal import Decimal

import pytest

from src.models import CartItem, Category, Coupon, CouponType
from src.validation import ValidationError, validate_order


def test_validate_order_with_empty_cart_raises_validation_error(make_order):
    order = make_order(cart=[])

    with pytest.raises(ValidationError):
        validate_order(order)


def test_validate_order_with_nonempty_cart_does_not_raise(make_order):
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

    assert validate_order(order) is None


@pytest.mark.parametrize(
    "malformed_cep",
    [
        "01310000",    # missing hyphen
        "0131-0000",   # hyphen after fourth digit
        "01310-00",    # only two digits after hyphen
        "013100-000",  # six digits before hyphen
        "01310-0000",  # four digits after hyphen
        "ABCDE-000",   # non-digit characters before hyphen
        "",            # empty string
    ],
)
def test_validate_order_with_malformed_cep_raises_validation_error(make_order, malformed_cep):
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
    order.delivery_context.delivery_cep = malformed_cep

    with pytest.raises(ValidationError):
        validate_order(order)


def test_validate_order_with_well_formed_cep_does_not_raise(make_order):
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
    order.delivery_context.delivery_cep = "01310-000"

    assert validate_order(order) is None


def test_validate_order_with_negative_points_to_redeem_raises_validation_error(make_order):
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
        validate_order(order)


def test_validate_order_with_points_to_redeem_exceeding_balance_raises_validation_error(make_order):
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
        validate_order(order)


def test_validate_order_with_points_to_redeem_equal_to_balance_does_not_raise(make_order):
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
    order.points_to_redeem = 100

    assert validate_order(order) is None


def _make_coupons(count):
    types = list(CouponType)
    return [
        Coupon(coupon_id=f"c{i}", coupon_type=types[i % len(types)])
        for i in range(count)
    ]


def test_validate_order_with_four_coupons_raises_validation_error(make_order):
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
    order.coupons = _make_coupons(4)

    with pytest.raises(ValidationError):
        validate_order(order)


def test_validate_order_with_three_coupons_does_not_raise(make_order):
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
    order.coupons = _make_coupons(3)

    assert validate_order(order) is None


def test_validate_order_with_two_coupons_of_same_type_raises_validation_error(make_order):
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
    order.coupons = [
        Coupon(coupon_id="c1", coupon_type=CouponType.PERCENTAGE),
        Coupon(coupon_id="c2", coupon_type=CouponType.PERCENTAGE),
    ]

    with pytest.raises(ValidationError):
        validate_order(order)


def test_validate_order_with_duplicate_coupon_type_among_distinct_coupons_raises_validation_error(make_order):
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
    order.coupons = [
        Coupon(coupon_id="c1", coupon_type=CouponType.FIXED_VALUE),
        Coupon(coupon_id="c2", coupon_type=CouponType.VIP),
        Coupon(coupon_id="c3", coupon_type=CouponType.FIXED_VALUE),
    ]

    with pytest.raises(ValidationError):
        validate_order(order)


def test_validate_order_with_all_distinct_coupon_types_does_not_raise(make_order):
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
    order.coupons = [
        Coupon(coupon_id="c1", coupon_type=CouponType.PERCENTAGE),
        Coupon(coupon_id="c2", coupon_type=CouponType.FIXED_VALUE),
        Coupon(coupon_id="c3", coupon_type=CouponType.FREE_SHIPPING),
    ]

    assert validate_order(order) is None
