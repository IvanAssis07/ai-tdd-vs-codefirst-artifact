# E-commerce Pricing Engine — Domain Specification (Core Business Rules)

## Stage 1: Base Entities and Inputs

The central entity of the pricing engine is the **Order**: a complete pricing context that includes the cart, the customer, applied coupons, requested points redemption, the chosen payment method, and the delivery destination. The system operates in a fully deterministic fashion: all results derive exclusively from the input attributes, without random number generation (RNG), external API calls, or persistent state mutation. The engine receives inputs and returns a `PricingResult`; it does not update customer balances or persist orders.

All monetary values are expressed in Brazilian Real (BRL). All arithmetic on monetary values uses decimal precision with two-place rounding (half-to-even) applied only at the final effectivation step (Stage 2, Step 7).

### 1.1 Cart

The cart is a non-empty list of **Cart Items**. Each Cart Item has the following attributes:

* `product_id` (string).
* `category` (enumerated; `ELECTRONICS`, `BOOKS`, `CLOTHING`, `FOOD`).
* `unit_price` (decimal, BRL, must be `> 0`).
* `quantity` (integer, must be `>= 1`).
* `promo_discount_pct` (integer, optional, range `0–50`). Per-item promotional discount applied in Step 2.

A cart with zero items is invalid and causes the pricing call to fail before any pipeline execution.

### 1.2 Customer

The customer entity carries the state attributes that condition pricing rules. All customer attributes are **inputs** to the engine — the engine never computes them from history.

* `customer_id` (string).
* `tier` (enumerated: `BRONZE`, `SILVER`, `GOLD`, `DIAMOND`).
* `points_balance` (integer, `>= 0`). Total points available for redemption.
* `is_first_purchase` (boolean). True if the customer has never completed a purchase.
* `has_open_order` (boolean). True if the customer has at least one prior order pending payment.

### 1.3 Coupons Input

A list of coupons the customer is attempting to apply. Each coupon entry has a `coupon_id` (string), a `coupon_type` (one of six values defined in Stage 3, Section 3.1), and type-specific parameters.

The maximum number of coupons accepted in a single order is **three** (`MAX_COUPON_SLOTS = 3`). Inputs exceeding this limit cause the pricing call to fail before any pipeline execution. Two coupons of the same `coupon_type` in the same order also cause the pricing call to fail.

### 1.4 Points Redemption Input

A single integer input: `points_to_redeem` (default `0`). The engine validates:

* `points_to_redeem >= 0`.
* `points_to_redeem <= customer.points_balance`.

Each redeemed point abates BRL 0.01 from the running subtotal in Step 4b. Invalid values cause the pricing call to fail before pipeline execution.

### 1.5 Payment Method

* `method_type` (enumerated: `PIX`, `CREDIT_CARD`, `BOLETO`).
* `installments` (integer, `1 <= x <= 12`). Applicable only to `CREDIT_CARD`; ignored otherwise.

Payment-method behavior is defined in Step 6 of the pipeline.

### 1.6 Delivery Context

A single field: `delivery_cep` (string, eight digits, format `00000-000`). The engine extracts the **first digit** to determine the shipping region (see Step 5). Malformed CEPs cause the pricing call to fail before pipeline execution.

### 1.7 Pricing Result (Output)

The engine returns a `PricingResult` object with the following fields:

* `final_total` (decimal, BRL). The amount the customer pays.
* `gross_subtotal` (decimal, BRL). Sum of all items before any discount.
* `discount_applied` (decimal, BRL). Total monetary discount applied across promotions, coupons, and points redemption (does not include shipping or payment-method adjustments).
* `shipping_applied` (decimal, BRL). Final shipping cost (`0` if free).
* `payment_adjustment` (decimal, BRL). Signed value: negative if a cash discount was applied, positive if interest was added, zero otherwise.
* `points_redeemed` (integer). Equal to the input `points_to_redeem`.
* `points_earned` (integer). Points credited to the customer from this order.
* `applied_coupons` (list of strings). `coupon_id`s of coupons effectively applied.
* `rejected_coupons` (list of objects). For each rejected coupon: `{coupon_id, reason}`, where `reason` is drawn from the enumeration in Section 1.8.

### 1.8 Rejection Reasons (Closed Enumeration)

A coupon may be rejected at the input-validation step or at any point during Step 3. Rejection reasons form a **closed enumeration** — the engine never returns a reason outside this list:

1. `DIAMOND_EXCLUSIVITY` — Diamond tier cannot stack Percentage and Fixed Value coupons; the Fixed Value coupon is rejected.
2. `FIRST_PURCHASE_BLOCKED` — First-Purchase coupon presented while `is_first_purchase == False` or while `has_open_order == True`.
3. `TIER_INSUFFICIENT` — VIP coupon presented while `tier` is below Gold.
4. `SLOT_LIMIT` — Coupon presented in input but the slot cap (`MAX_COUPON_SLOTS = 3`) was already filled by earlier coupons.
5. `MINIMUM_ORDER_NOT_MET` — Fixed Value coupon presented while the running subtotal is below its required `min_subtotal` threshold.
6. `SHIPPING_FREE_REDUNDANT` — Free Shipping coupon presented while shipping is already free (Diamond tier, or pre-shipping subtotal `>= 200.00`).
7. `CATEGORY_NOT_ELIGIBLE` — Category coupon presented while the cart contains no items of the target category.

---

## Stage 2: Pricing Pipeline (Sequential Steps)

Pricing operates as a strict sequence of seven steps. Each step reads the state produced by prior steps; the order is mathematically critical and immutable. No step is skippable — steps that result in no-ops (e.g., no coupon to apply) still execute their guards.

### Step 1: Gross Subtotal

For each item in the cart, compute `item_total = unit_price * quantity`. Sum across items to obtain `gross_subtotal`. This value is preserved unchanged in the output and serves as the baseline for all subsequent operations.

### Step 2: Per-Item Promotions

For each item carrying a `promo_discount_pct > 0`, apply the discount directly to its `item_total`:

```
item_total_after_promo = item_total * (1 - promo_discount_pct / 100)
```

Sum across all items (with promotions applied where present) to produce `promoted_subtotal`. Items without `promo_discount_pct` (or with value `0`) pass through unchanged.

### Step 3: Coupon Application

Coupons are evaluated in a **fixed catalog order**: `Percentage → Fixed Value → Free Shipping → Category → First-Purchase → VIP`. If multiple coupons of types not in this list are present, they are evaluated in input order (this scenario is not reachable in the current catalog, but the rule is fixed for forward compatibility).

For each coupon in evaluation order:

1. The engine validates eligibility (tier requirements, `is_first_purchase` flag, `has_open_order` flag, `min_subtotal` threshold, category match, exclusivity rules). If invalid, the coupon is added to `rejected_coupons` with the appropriate reason from Section 1.8, and evaluation continues to the next coupon.
2. The engine computes the coupon's monetary effect on the running subtotal.
3. The effect is applied; the running subtotal is updated.

Coupons with monetary impact (Percentage, Fixed Value, Category, First-Purchase, VIP) operate on the running subtotal. The Free Shipping coupon does **not** affect the running subtotal — it sets a flag consumed by Step 5.

After this step, the engine produces `discounted_subtotal`.

### Step 4: Loyalty Program and Points

This step executes two related substeps in order:

**Step 4a — Tier Multiplier on VIP Discount.** If a VIP coupon was applied in Step 3, the discount it produced is replaced by `vip_base_discount * tier_factor`, where `tier_factor` is `1.0` for Gold and `1.5` for Diamond. The running subtotal is adjusted accordingly (the original VIP discount is reverted and the multiplied discount is applied). For all other tiers and for orders without an applied VIP coupon, Step 4a is a no-op.

**Step 4b — Points Redemption.** If `points_to_redeem > 0`, the engine abates `points_to_redeem * 0.01` from the running subtotal. Points redemption affects the subtotal only; it does not modify shipping or payment-method adjustments.

After Step 4, the engine produces `pre_shipping_total`.

### Step 5: Shipping Calculation

Shipping cost is determined by two factors: the **shipping region** (derived from the first digit of `delivery_cep`) and the **item-count band** (sum of `quantity` across all items).

**Base shipping by region:**

| Region (first CEP digit) | Base Shipping (BRL) |
|---|---|
| 0–1 | 10.00 |
| 2–3 | 15.00 |
| 4–5 | 25.00 |
| 6–7 | 35.00 |
| 8–9 | 20.00 |

**Item-count band multiplier:**

| Total items | Multiplier |
|---|---|
| 1 ≤ items ≤ 5 | 1.0 |
| 6 ≤ items ≤ 15 | 1.5 |
| items ≥ 16 | 2.0 |

The default shipping cost is `base * band_multiplier`.

**Free shipping conditions (evaluated in this order):**

1. If `customer.tier == DIAMOND` → `shipping_applied = 0`.
2. Else if `pre_shipping_total >= 200.00` → `shipping_applied = 0`.
3. Else if a valid Free Shipping coupon was applied in Step 3 → `shipping_applied = 0`.
4. Otherwise → `shipping_applied = base * band_multiplier`.

### Step 6: Payment Method Adjustment

The payment method modifies the combined value `combined = pre_shipping_total + shipping_applied`:

* **PIX:** `final_pre_round = combined * 0.95`. The 5% reduction is recorded as `payment_adjustment = -(combined * 0.05)` (negative).
* **BOLETO:** `final_pre_round = combined`. `payment_adjustment = 0`.
* **CREDIT_CARD:**
  * `1 <= installments <= 6`: `final_pre_round = combined`. `payment_adjustment = 0`.
  * `7 <= installments <= 12`: `interest_rate = (installments - 6) * 0.02`. `final_pre_round = combined * (1 + interest_rate)`. `payment_adjustment = combined * interest_rate` (positive).

PIX cash discount and credit card interest are mutually exclusive by `method_type` — no combination check is required.

### Step 7: Finalization

The engine applies the following operations in strict order:

1. **Minimum Order Truncation.** If `0 < final_pre_round < 10.00`, the surplus discount is truncated: `final_total = 10.00`. The truncated amount is discarded (not refunded, not credited). If `final_pre_round == 0` exactly, the order is accepted as fully comp'd: `final_total = 0`.
2. **Zero Floor.** `final_total = max(0, final_total)`.
3. **Rounding.** `final_total` is rounded half-to-even to two decimal places.
4. **Points Earned Calculation.**
   * Base: `points_base = floor(final_total * 0.05)`.
   * Tier multiplier: `tier_factor = customer.tier_factor` (Bronze `1.0`, Silver `1.2`, Gold `1.5`, Diamond `2.0`).
   * **Exclusivity:** if `points_to_redeem > 0`, `tier_factor` collapses to `1.0` for this order.
   * `points_earned = points_base * tier_factor`.
5. **Open Order Block.** If `customer.has_open_order == True`, `points_earned` is forced to `0` regardless of all other factors.

The `PricingResult` is assembled and returned.

---

## Stage 3: Coupons, Loyalty, and Points — Detailed Rules

### 3.1 Coupon Catalog

The engine supports six coupon types. Each has fixed evaluation rules.

| # | Type | Parameters | Effect | Rejection Conditions |
|---|---|---|---|---|
| 1 | **Percentage** | `percent` (1–30), `max_abatement` (BRL) | Reduces running subtotal by `min(subtotal * percent/100, max_abatement)`. | None at coupon level (Diamond rule applies to Fixed Value, not to this). |
| 2 | **Fixed Value** | `amount` (BRL), `min_subtotal` (BRL) | Reduces running subtotal by `amount`. | `MINIMUM_ORDER_NOT_MET` if running subtotal `< min_subtotal`. `DIAMOND_EXCLUSIVITY` if `tier == DIAMOND` and a Percentage coupon was also applied. |
| 3 | **Free Shipping** | (none) | Sets a flag consumed by Step 5 to zero shipping cost. | `SHIPPING_FREE_REDUNDANT` if `tier == DIAMOND` or `pre_shipping_total >= 200.00` already grants free shipping. |
| 4 | **Category** | `target_category`, `percent` (1–50) | Reduces by `percent%` the portion of the running subtotal arising from items whose `category == target_category`. | `CATEGORY_NOT_ELIGIBLE` if no cart item matches `target_category`. |
| 5 | **First-Purchase** | (fixed: `percent = 15`) | Reduces running subtotal by 15%. | `FIRST_PURCHASE_BLOCKED` if `is_first_purchase == False` or `has_open_order == True`. |
| 6 | **VIP** | `amount` (BRL) | Flat reduction on running subtotal; effective value is multiplied by `tier_factor` in Step 4a. | `TIER_INSUFFICIENT` if `tier < GOLD`. |

### 3.2 Coupon Stacking Rules

* **Slot limit.** At most three coupons per order (`MAX_COUPON_SLOTS = 3`). A fourth coupon at input causes the pricing call to fail with reason `SLOT_LIMIT` reported at validation.
* **Single-instance constraint.** No two coupons of the same `coupon_type` may be present. Duplicates at input cause the pricing call to fail before pipeline execution.
* **Diamond Exclusivity.** If `tier == DIAMOND` and both a Percentage coupon and a Fixed Value coupon are present, the Percentage coupon is applied and the Fixed Value coupon is rejected with reason `DIAMOND_EXCLUSIVITY`. The Percentage coupon takes strict priority by catalog order.
* **No other type-pair exclusions** apply. All other combinations of distinct coupon types are valid for any tier, subject to each coupon's individual eligibility rules in Section 3.1.

### 3.3 Loyalty Tiers

The customer's tier is an **input attribute**; the engine does not compute it. Each tier produces three categories of effect:

| Tier | Points Multiplier (earning) | Free Shipping | VIP Eligibility | Diamond Exclusivity Rule |
|---|---|---|---|---|
| Bronze | 1.0 | No | No | No |
| Silver | 1.2 | No | No | No |
| Gold | 1.5 | No | Yes | No |
| Diamond | 2.0 | Yes (automatic) | Yes (with 1.5× discount) | Yes (blocks Percentage + Fixed Value simultaneously) |

Tier effects manifest at three pipeline locations: Step 4a (VIP discount multiplier), Step 5 (Diamond free shipping), and Step 7 (points earned multiplier).

### 3.4 Points System

Points are tracked as a customer attribute (`points_balance`, integer) and a per-order input (`points_to_redeem`, integer). The engine performs two operations:

**Redemption (Step 4b).** Each redeemed point abates `BRL 0.01` from the running subtotal. The engine validates `0 <= points_to_redeem <= customer.points_balance`; out-of-range values cause the pricing call to fail.

**Earning (Step 7).** The customer earns `floor(final_total * 0.05) * tier_factor` points from the order. The engine returns this value in the output (`points_earned`) — it does not mutate `customer.points_balance`.

**Exclusivity Rule (the core anti-abuse constraint).** If `points_to_redeem > 0`, the tier multiplier on points earned **collapses to 1.0** for this order. The customer chooses between redeeming now (and earning at base rate) or accumulating now (and earning at tier rate); the engine never applies both benefits simultaneously.

**Open Order Block.** If `customer.has_open_order == True`, `points_earned = 0` regardless of all other factors. This applies after all other points calculations.

### 3.5 Cross-Mechanism Interference Map

The following table enumerates every cross-mechanism rule in the system. Every edge case in Stage 4 derives from one or more of these interactions.

| # | Trigger | Affected | Effect |
|---|---|---|---|
| 1 | `tier == DIAMOND` | Step 5 shipping | Automatic free shipping |
| 2 | `tier == DIAMOND` | Step 3 coupon stack | Blocks Percentage + Fixed Value simultaneously |
| 3 | `tier ∈ {GOLD, DIAMOND}` | VIP coupon eligibility | Unlocks `TIER_INSUFFICIENT` gate |
| 4 | `tier == DIAMOND` + VIP applied | Step 4a | Multiplies VIP discount by 1.5 |
| 5 | `points_to_redeem > 0` | Step 7 points earned | Tier multiplier collapses to 1.0 |
| 6 | `has_open_order == True` | Step 3 First-Purchase coupon | Rejected with `FIRST_PURCHASE_BLOCKED` |
| 7 | `has_open_order == True` | Step 7 points earned | Forced to 0 |
| 8 | Percentage applied + Fixed Value applied | Diamond customer | Mutual exclusion (Fixed rejected) |
| 9 | `pre_shipping_total >= 200.00` | Step 5 shipping | Free shipping; Free Shipping coupon rejected as `SHIPPING_FREE_REDUNDANT` |
| 10 | `0 < final_pre_round < 10.00` | Step 7 truncation | Final total clamped to 10.00; excess discount discarded |

---

## Stage 4: Edge Cases

The cases below define expected system behavior under conflict, simultaneous activation, or boundary conditions. Each case states a strict rule. Where applicable, an explicit **boundary case** is included for mutation testing — these are scenarios where a single-operator mutation (`>` vs `>=`, off-by-one constant) produces a detectably different output.

### Edge Case 1: Dual Lower Bounds (Zero Floor + Minimum Order)

The system enforces two distinct lower limits on monetary values:

* **Rule A — Zero Floor.** No intermediate value in the pipeline (any subtotal, the shipping cost, the combined total before payment adjustment) may go below zero. Operations that would yield a negative value are clamped: `value = max(0, computed_value)`.
* **Rule B — Minimum Order.** The final total after all pipeline steps must respect a floor of **BRL 10.00**. If accumulated discounts bring `final_pre_round` to a value strictly between 0 and 9.99 (i.e., `0 < final_pre_round < 10.00`), the engine truncates the surplus: `final_total = 10.00`. The truncated amount is discarded.

The exception is `final_pre_round == 0` exactly, which is allowed as a fully comp'd order.

*Boundary case:* an order with `final_pre_round = 9.99` triggers truncation (`final_total = 10.00`). An order with `final_pre_round = 10.00` does **not** trigger truncation (`final_total = 10.00` by passthrough). A mutant that reassigns the clamp constant to `9.99` instead of `10.00` is killed by any test that asserts `final_total == 10.00` for an input designed to produce `final_pre_round` exactly on the boundary.

### Edge Case 2: The Free Shipping Triangle

When two or more free-shipping conditions are simultaneously true (Diamond tier, an applied Free Shipping coupon, and `pre_shipping_total >= 200.00`), only one mechanism produces the free shipping; the others are evaluated only insofar as they cause coupon rejection.

* The Diamond tier check is evaluated **first**. If `tier == DIAMOND`, the Free Shipping coupon is rejected with reason `SHIPPING_FREE_REDUNDANT`.
* The subtotal check (`pre_shipping_total >= 200.00`) is evaluated **after** the coupon eligibility check. If the subtotal alone would grant free shipping for a non-Diamond customer, the Free Shipping coupon is still rejected with reason `SHIPPING_FREE_REDUNDANT`.
* Evaluation order is fixed: Diamond → Coupon eligibility → Subtotal threshold.

*Boundary case:* a Gold customer with `pre_shipping_total == 200.00` exactly and a Free Shipping coupon. The coupon is rejected (`SHIPPING_FREE_REDUNDANT`) because the subtotal threshold grants free shipping. A mutant using `>` instead of `>=` for the subtotal check would accept the coupon at exactly 200.00 — killed by this test.

### Edge Case 3: Percentage Before Fixed Value (Application Order)

When both a Percentage coupon and a Fixed Value coupon are applied (only possible for non-Diamond tiers), the Percentage coupon is applied **first** by catalog order, before the Fixed Value coupon. The order is non-commutative when a `max_abatement` cap is involved.

For a subtotal of BRL 100, a 20% Percentage coupon (no relevant cap), and a BRL 10 Fixed Value coupon:

* Correct (Percentage → Fixed): `100 * 0.80 = 80; 80 - 10 = 70`.
* Incorrect (Fixed → Percentage): `100 - 10 = 90; 90 * 0.80 = 72`.

A mutant that swaps the application order yields `72` instead of `70`.

*Boundary case:* an order with a Percentage coupon that reaches its `max_abatement` cap. For a subtotal of BRL 200, a Percentage coupon with `percent = 30` and `max_abatement = 50`, and a Fixed Value coupon of BRL 20: `min(200 * 0.30, 50) = 50; 200 - 50 = 150; 150 - 20 = 130`. A mutant that ignores the cap yields `200 - 60 - 20 = 120` — killed.

### Edge Case 4: Diamond Exclusivity Independent of Slot Count

A Diamond customer presenting only a Percentage and a Fixed Value coupon (two coupons, well below the slot limit) must still trigger Diamond Exclusivity. The Fixed Value coupon is rejected regardless of whether a third coupon is present, and regardless of whether the Fixed Value coupon would otherwise be valid.

*Boundary case:* a Diamond customer with two coupons (Percentage + Fixed Value), where the Fixed Value coupon satisfies its `min_subtotal` and would yield a larger discount than the Percentage. The Fixed Value is still rejected with `DIAMOND_EXCLUSIVITY`. A mutant that activates exclusivity only when `len(input_coupons) >= 3`, or that applies the larger discount instead of the catalog-prior one, is killed.

### Edge Case 5: Fixed Value Coupon and Points Redemption Both Targeting Subtotal

Both the Fixed Value coupon (Step 3) and Points Redemption (Step 4b) abate absolute monetary values from the running subtotal. The application order is **strict**: Fixed Value coupon in Step 3, Points Redemption in Step 4b. The Zero Floor (Edge Case 1, Rule A) clamps any intermediate value that would go negative.

*Boundary case:* `promoted_subtotal = 50.00`, Fixed Value coupon of BRL 30 (with `min_subtotal = 40`), and `points_to_redeem = 2500` (BRL 25.00 abatement). Step 3 applies the Fixed Value: `50 - 30 = 20`. Step 4b applies points: `20 - 25 = -5 → clamped to 0`. Shipping then applies (say, BRL 15, region 2–3, single item band). `final_pre_round = 0 + 15 = 15`. Minimum Order does not trigger (`15 > 10`). A mutant that applies points before the Fixed Value coupon — or that fails to clamp at zero in Step 4b — produces a different `pre_shipping_total`, detectable by asserting on `discount_applied`.

### Edge Case 6: Credit Card Installments Threshold

Interest applies starting at **7 installments**. At 1–6 installments, `payment_adjustment = 0` exactly. At 7+, `payment_adjustment > 0`.

*Boundary case:* an order with `installments = 6` produces `payment_adjustment = 0`. An order with `installments = 7` produces `payment_adjustment = combined * 0.02`. A mutant using `>= 6` instead of `> 6` (or, equivalently, `>= 7` instead of `> 7` with constants shifted) would apply 0% interest at 7 installments, or 2% interest at 6 — both killed by tests asserting on the boundary values.

### Edge Case 7: Tier Multiplier Cancellation on Points Earning

The exclusivity rule of Section 3.4 is binary, not proportional. For a Diamond customer with `final_total = 100.00`:

* `points_to_redeem == 0` → `points_earned = floor(100 * 0.05) * 2.0 = 10`.
* `points_to_redeem == 1` (one point redeemed, BRL 0.01 abated) → `points_earned = floor(100 * 0.05) * 1.0 = 5`.

The collapse happens at any positive redemption, regardless of magnitude.

*Boundary case:* a Diamond customer redeeming exactly 1 point. `points_redeemed = 1`, and `points_earned = 5`, not `10`. A mutant using `points_to_redeem > 1` instead of `points_to_redeem > 0` to gate the multiplier collapse would incorrectly preserve the tier multiplier at this boundary — killed.

### Edge Case 8: Item-Count Band Boundaries

The shipping band multiplier transitions at exactly 5 and 15 items.

*Boundary case 1:* an order with exactly 5 items uses `band_multiplier = 1.0`. A mutant using `< 5` or `<= 4` instead of `<= 5` applies `band_multiplier = 1.5` at 5 items — killed.

*Boundary case 2:* an order with exactly 15 items uses `band_multiplier = 1.5`. A mutant using `< 15` or `<= 14` instead of `<= 15` applies `band_multiplier = 2.0` at 15 items — killed.

A parallel boundary applies to the CEP region transitions: a CEP starting with `1` uses base BRL 10.00; a CEP starting with `2` uses base BRL 15.00. A mutant changing the region assignment boundary is killed by a test pair at `1xxxx-xxx` and `2xxxx-xxx`.

### Edge Case 9: The Borderline Diamond Customer (Cascading Composition)

The system's most complex composition scenario, exercising six cross-mechanism rules in a single order. This case serves both as a specification of expected behavior and as a master integration test.

**Input:**

* Customer: Diamond tier, `has_open_order = True`, `points_balance = 5000`, `is_first_purchase = False`.
* Cart: 4 items, `gross_subtotal = 250.00`, no per-item promotions.
* Coupons: Percentage (`percent = 30`, `max_abatement = 50.00`), Fixed Value (`amount = 20.00`, `min_subtotal = 40.00`), Free Shipping.
* `points_to_redeem = 1500` (BRL 15.00 abatement).
* Payment: `PIX`.
* `delivery_cep` in region 4–5 (base shipping BRL 25.00).

**Expected resolution:**

1. **Step 1:** `gross_subtotal = 250.00`.
2. **Step 2:** no per-item promotions → `promoted_subtotal = 250.00`.
3. **Step 3 (coupons, fixed order):**
   * Percentage: `min(250 * 0.30, 50) = 50.00`. Applied. Running subtotal: `200.00`.
   * Fixed Value: rejected with `DIAMOND_EXCLUSIVITY` (Cross-rule 8).
   * Free Shipping: rejected with `SHIPPING_FREE_REDUNDANT` (Cross-rule 1; Diamond grants free shipping).
4. **Step 4a:** no VIP coupon → no-op.
5. **Step 4b:** points redemption: `200.00 - 15.00 = 185.00`. `pre_shipping_total = 185.00`.
6. **Step 5:** Diamond → `shipping_applied = 0` (Cross-rule 1).
7. **Step 6:** PIX: `combined = 185.00 + 0 = 185.00`. `final_pre_round = 185.00 * 0.95 = 175.75`. `payment_adjustment = -9.25`.
8. **Step 7:**
   * Minimum Order: `175.75 > 10.00`, no truncation.
   * Zero Floor: not triggered.
   * Rounding: `final_total = 175.75`.
   * Points earned: `floor(175.75 * 0.05) = 8`. Tier multiplier collapses to `1.0` (Cross-rule 5: `points_to_redeem > 0`). `points_earned = 8 * 1.0 = 8`. Open Order Block (Cross-rule 7): `points_earned = 0`.

**Expected output:**

* `final_total = 175.75`
* `gross_subtotal = 250.00`
* `discount_applied = 65.00` (50.00 from Percentage + 15.00 from Points Redemption)
* `shipping_applied = 0`
* `payment_adjustment = -9.25`
* `points_redeemed = 1500`
* `points_earned = 0`
* `applied_coupons = ["<Percentage coupon_id>"]`
* `rejected_coupons = [{Fixed Value, DIAMOND_EXCLUSIVITY}, {Free Shipping, SHIPPING_FREE_REDUNDANT}]`

**Cross-mechanism rules exercised:** 1, 2, 5, 7, 8, 9 from Section 3.5 — six of ten in a single order.

A mutant that misorders any pipeline step, that records the wrong rejection reason, that fails to collapse the tier multiplier, that fails to apply the Open Order Block, or that miscalculates the PIX adjustment is killed by any test asserting on the full output object. This edge case is designed as the central composition test of the engine.
