from __future__ import annotations

import pytest

from src.models import (
    Customer,
    CustomerTier,
    DeliveryContext,
    Order,
    PaymentMethod,
    PaymentMethodType,
)


@pytest.fixture
def make_order():
    def _make_order(cart):
        return Order(
            cart=cart,
            customer=Customer(
                customer_id="cust-1",
                tier=CustomerTier.BRONZE,
                points_balance=0,
                is_first_purchase=False,
                has_open_order=False,
            ),
            coupons=[],
            points_to_redeem=0,
            payment_method=PaymentMethod(
                method_type=PaymentMethodType.BOLETO,
                installments=1,
            ),
            delivery_context=DeliveryContext(delivery_cep="01310-000"),
        )

    return _make_order
