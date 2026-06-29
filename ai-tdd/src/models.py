from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import List, Optional

class Category(str, Enum):
    ELECTRONICS = "ELECTRONICS"
    BOOKS = "BOOKS"
    CLOTHING = "CLOTHING"
    FOOD = "FOOD"


class CustomerTier(str, Enum):
    BRONZE = "BRONZE"
    SILVER = "SILVER"
    GOLD = "GOLD"
    DIAMOND = "DIAMOND"


class CouponType(str, Enum):
    PERCENTAGE = "PERCENTAGE"
    FIXED_VALUE = "FIXED_VALUE"
    FREE_SHIPPING = "FREE_SHIPPING"
    CATEGORY = "CATEGORY"
    FIRST_PURCHASE = "FIRST_PURCHASE"
    VIP = "VIP"


class PaymentMethodType(str, Enum):
    PIX = "PIX"
    CREDIT_CARD = "CREDIT_CARD"
    BOLETO = "BOLETO"


class RejectionReason(str, Enum):
    DIAMOND_EXCLUSIVITY = "DIAMOND_EXCLUSIVITY"
    FIRST_PURCHASE_BLOCKED = "FIRST_PURCHASE_BLOCKED"
    TIER_INSUFFICIENT = "TIER_INSUFFICIENT"
    SLOT_LIMIT = "SLOT_LIMIT"
    MINIMUM_ORDER_NOT_MET = "MINIMUM_ORDER_NOT_MET"
    SHIPPING_FREE_REDUNDANT = "SHIPPING_FREE_REDUNDANT"
    CATEGORY_NOT_ELIGIBLE = "CATEGORY_NOT_ELIGIBLE"

@dataclass
class CartItem:
    product_id: str
    category: Category
    unit_price: Decimal           # BRL, > 0
    quantity: int                 # >= 1
    promo_discount_pct: Optional[int] = None  # 0–50

@dataclass
class Customer:
    customer_id: str
    tier: CustomerTier
    points_balance: int           # >= 0
    is_first_purchase: bool
    has_open_order: bool

@dataclass
class Coupon:
    coupon_id: str
    coupon_type: CouponType


@dataclass
class PercentageCoupon(Coupon):
    percent: int                  # 1–30
    max_abatement: Decimal        # BRL ceiling on abatement


@dataclass
class FixedValueCoupon(Coupon):
    amount: Decimal               # BRL reduction
    min_subtotal: Decimal         # BRL minimum subtotal required


@dataclass
class FreeShippingCoupon(Coupon):
    pass                          # no type-specific parameters


@dataclass
class CategoryCoupon(Coupon):
    target_category: Category
    percent: int                  # 1–50


@dataclass
class FirstPurchaseCoupon(Coupon):
    pass


@dataclass
class VIPCoupon(Coupon):
    amount: Decimal               # BRL

@dataclass
class PaymentMethod:
    method_type: PaymentMethodType
    installments: int             # 1–12

@dataclass
class DeliveryContext:
    delivery_cep: str             # 8-digit string, format 00000-000

@dataclass
class Order:
    cart: List[CartItem]
    customer: Customer
    coupons: List[Coupon]
    points_to_redeem: int         # default 0
    payment_method: PaymentMethod
    delivery_context: DeliveryContext

@dataclass
class RejectedCoupon:
    coupon_id: str
    reason: RejectionReason

@dataclass
class CouponApplicationResult:
    discounted_subtotal: Decimal
    applied_coupons: List[str]
    rejected_coupons: List[RejectedCoupon]
    free_shipping_flag: bool
    vip_base_discount: Optional[Decimal]


@dataclass
class PaymentAdjustmentResult:
    final_pre_round: Decimal
    payment_adjustment: Decimal


@dataclass
class FinalizationResult:
    final_total: Decimal
    points_earned: int

@dataclass
class PricingResult:
    final_total: Decimal
    gross_subtotal: Decimal
    discount_applied: Decimal
    shipping_applied: Decimal
    payment_adjustment: Decimal
    points_redeemed: int
    points_earned: int
    applied_coupons: List[str]
    rejected_coupons: List[RejectedCoupon]
