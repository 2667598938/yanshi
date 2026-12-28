-- 仅用于受控只读副本。单号仅供授权人员本地定位，外发前用代号替换。
-- 返回需复核的订单，不执行退款、补发或状态修正。金额单位为分。
WITH orders AS (
    SELECT 'online' AS channel, id, order_no, user_id, status, amount_cents, currency,
           coupon_id, payment_status, fulfillment_status, refunded_cents,
           'commerce:' || order_no AS grant_key
    FROM commerce_orders
    UNION ALL
    SELECT source, id, order_no, user_id, status, amount_cents, currency, coupon_id,
           NULL, NULL, NULL, 'manual:' || order_no
    FROM commerce_manual_orders
), entries AS (
    SELECT 'online' AS channel, order_id, account, direction, amount_cents, units
    FROM commerce_ledger
    UNION ALL
    SELECT o.source, e.order_id, e.account, e.direction, e.amount_cents, e.units
    FROM commerce_manual_ledger e JOIN commerce_manual_orders o ON o.id = e.order_id
), ledger AS (
    SELECT channel, order_id,
           SUM(CASE WHEN account = 'cash' AND direction = 'credit' THEN 1 ELSE 0 END) AS receipts,
           SUM(CASE WHEN account = 'cash' AND direction = 'credit' THEN amount_cents ELSE 0 END) AS cash_in,
           SUM(CASE WHEN account = 'cash' AND direction = 'debit' THEN amount_cents ELSE 0 END) AS cash_out,
           SUM(CASE WHEN account = 'cash' AND direction = 'debit' THEN 1 ELSE 0 END) AS reversals,
           SUM(CASE WHEN account IN ('membership','token') AND direction = 'credit' THEN 1 ELSE 0 END) AS grants,
           SUM(CASE WHEN account IN ('membership','token') AND direction = 'debit' THEN 1 ELSE 0 END) AS revoked,
           SUM(CASE WHEN account = 'token' AND direction = 'credit' THEN units ELSE 0 END) AS tokens
    FROM entries GROUP BY channel, order_id
), paid AS (
    SELECT order_id, COUNT(*) AS trades, SUM(amount_cents) AS total, MIN(currency) AS currency
    FROM commerce_payments WHERE status IN ('paid','refunded') GROUP BY order_id
), refunds AS (
    SELECT order_id, SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) AS successes,
           SUM(CASE WHEN status = 'success' THEN amount_cents ELSE 0 END) AS total,
           SUM(CASE WHEN status IN ('requested','approved','processing','failed') THEN 1 ELSE 0 END) AS pending
    FROM commerce_refunds GROUP BY order_id
), uses AS (
    SELECT coupon_id, COUNT(*) AS uses_count FROM orders
    WHERE status IN ('fulfilled','refunded') AND coupon_id IS NOT NULL GROUP BY coupon_id
), checks AS (
    SELECT o.channel, o.order_no, o.status, o.amount_cents, o.currency,
           COALESCE(p.trades,0) AS trades, COALESCE(p.total,0) AS payment_cents,
           COALESCE(l.cash_in,0) AS received_cents, COALESCE(l.cash_out,0) AS reversed_cents,
           COALESCE(l.grants,0) AS grants, COALESCE(l.revoked,0) AS revoked,
           c.status AS coupon_status, w.available, w.reserved,
           CASE
             WHEN o.channel = 'online' AND (
                 (o.payment_status = 'paid' AND (COALESCE(p.trades,0) <> 1 OR p.total <> o.amount_cents OR p.currency <> o.currency))
                 OR (o.payment_status <> 'paid' AND COALESCE(p.trades,0) > 0)
                 OR (o.status IN ('fulfilled','refunded') AND (o.payment_status <> 'paid' OR o.fulfillment_status <> 'done'))
             ) THEN 'trade_mismatch'
             WHEN o.status IN ('paid','confirmed','partially_refunded','refunding')
                  OR (o.channel = 'online' AND o.payment_status = 'paid' AND o.fulfillment_status <> 'done')
                  THEN 'pending_reconciliation'
             WHEN COALESCE(l.grants,0) <> CASE WHEN o.status IN ('fulfilled','refunded') THEN 1 ELSE 0 END
                  OR COALESCE(l.revoked,0) <> CASE WHEN o.status = 'refunded' THEN 1 ELSE 0 END
                  THEN 'grant_mismatch'
             WHEN COALESCE(l.receipts,0) <> CASE WHEN o.status IN ('fulfilled','refunded') AND o.channel <> 'gift'
                  AND (o.amount_cents > 0 OR o.channel = 'online') THEN 1 ELSE 0 END
                  OR COALESCE(l.cash_in,0) <> CASE WHEN o.status IN ('fulfilled','refunded') AND o.channel <> 'gift' THEN o.amount_cents ELSE 0 END
                  THEN 'cash_mismatch'
             WHEN COALESCE(l.reversals,0) <> CASE WHEN o.status = 'refunded' THEN 1 ELSE 0 END
                  OR COALESCE(l.cash_out,0) <> CASE WHEN o.status = 'refunded' THEN o.amount_cents ELSE 0 END
                  OR (o.channel = 'online' AND (
                     COALESCE(r.successes,0) <> CASE WHEN o.status = 'refunded' THEN 1 ELSE 0 END
                     OR COALESCE(r.total,0) <> o.refunded_cents OR o.refunded_cents <> COALESCE(l.cash_out,0)
                  )) THEN 'refund_mismatch'
             WHEN o.coupon_id IS NOT NULL AND (
                 c.id IS NULL OR c.user_id <> o.user_id OR u.uses_count > 1
                 OR (o.status IN ('fulfilled','refunded') AND c.status <> 'used')
                 OR (o.status NOT IN ('fulfilled','refunded','cancelled','closed','rejected') AND
                    (c.status <> 'locked' OR COALESCE(c.locked_ref,'') <> o.order_no
                     OR c.locked_until IS NULL OR c.locked_until <= CURRENT_TIMESTAMP))
             ) THEN 'coupon_mismatch'
             WHEN l.tokens > 0 AND (w.id IS NULL OR (o.status = 'refunded' AND (w.available > 0 OR w.reserved > 0))
                  OR w.available + w.reserved > l.tokens) THEN 'wallet_mismatch'
             WHEN COALESCE(r.pending,0) > 0 THEN 'review_refund_and_wallet'
           END AS review_reason
    FROM orders o
    LEFT JOIN ledger l ON l.order_id = o.id AND l.channel = o.channel
    LEFT JOIN paid p ON p.order_id = o.id AND o.channel = 'online'
    LEFT JOIN refunds r ON r.order_id = o.id AND o.channel = 'online'
    LEFT JOIN marketing_coupons c ON c.id = o.coupon_id
    LEFT JOIN uses u ON u.coupon_id = o.coupon_id
    LEFT JOIN ai_wallet_buckets w ON w.user_id = o.user_id AND w.grant_key = o.grant_key
)
SELECT * FROM checks WHERE review_reason IS NOT NULL ORDER BY channel, order_no;
