from decimal import Decimal

import pytest

from src.models import (
    CartItem,
    Category,
    CouponType,
    Customer,
    CustomerTier,
    DeliveryContext,
    FreeShippingCoupon,
    Order,
    PaymentMethod,
    PaymentMethodType,
)
from src.validation import validate_order


def test_validate_order_empty_cart_raises():
    """US-01 AC1: validate_order rejects an Order whose cart is empty."""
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
        validate_order(order)


def test_validate_order_malformed_delivery_cep_raises():
    """US-02 AC1: validate_order rejects an Order whose delivery_cep does not match 00000-000."""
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
        coupons=[],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="12345678"),
    )

    with pytest.raises(Exception):
        validate_order(order)


def test_validate_order_points_to_redeem_exceeds_balance_raises():
    """US-03 AC2: validate_order rejects an Order whose points_to_redeem exceeds customer.points_balance."""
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
            points_balance=5,
            is_first_purchase=False,
            has_open_order=False,
        ),
        coupons=[],
        points_to_redeem=10,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    with pytest.raises(Exception):
        validate_order(order)


def test_validate_order_more_than_three_coupons_raises():
    """US-04 AC1: validate_order rejects an Order whose coupons list has more than three entries."""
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
            FreeShippingCoupon(coupon_id="CPN1", coupon_type=CouponType.FREE_SHIPPING),
            FreeShippingCoupon(coupon_id="CPN2", coupon_type=CouponType.FREE_SHIPPING),
            FreeShippingCoupon(coupon_id="CPN3", coupon_type=CouponType.FREE_SHIPPING),
            FreeShippingCoupon(coupon_id="CPN4", coupon_type=CouponType.FREE_SHIPPING),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    with pytest.raises(Exception):
        validate_order(order)


def test_validate_order_duplicate_coupon_types_raises():
    """US-05 AC1: validate_order rejects an Order whose coupons list contains two coupons sharing the same coupon_type."""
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
            FreeShippingCoupon(coupon_id="CPN1", coupon_type=CouponType.FREE_SHIPPING),
            FreeShippingCoupon(coupon_id="CPN2", coupon_type=CouponType.FREE_SHIPPING),
        ],
        points_to_redeem=0,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    with pytest.raises(Exception):
        validate_order(order)


def test_validate_order_negative_points_to_redeem_raises():
    """US-03 AC1: validate_order rejects an Order whose points_to_redeem is negative."""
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
        coupons=[],
        points_to_redeem=-1,
        payment_method=PaymentMethod(
            method_type=PaymentMethodType.PIX,
            installments=1,
        ),
        delivery_context=DeliveryContext(delivery_cep="00000-000"),
    )

    with pytest.raises(Exception):
        validate_order(order)
