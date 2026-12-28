-- Read-only inventory on an isolated pre-upgrade #299 snapshot.
-- Never infer release authority from a matching aggregate or a missing receipt.
WITH holds AS (
    SELECT order_id, COUNT(*) AS hold_count
    FROM commerce_refunds WHERE held_units <> 0 GROUP BY order_id
), evidence AS (
    SELECT bucket_id, actor_id, COUNT(*) AS hold_count, SUM(reserved_delta) AS held
    FROM ai_wallet_events
    WHERE kind = 'refund_hold' AND run_id IS NULL
      AND reserved_delta > 0 AND available_delta = -reserved_delta
    GROUP BY bucket_id, actor_id
)
SELECT r.refund_no, o.order_no, r.status, r.amount_cents, r.benefit_units,
       r.held_units, b.id AS bucket_id, b.reserved, b.expires_at, h.hold_count, e.held AS recorded_freeze,
       CASE WHEN o.id IS NULL OR o.user_id <> r.user_id OR b.id IS NULL
                 OR r.held_units <= 0 OR r.benefit_units IS NULL
                 OR r.benefit_units <> r.held_units OR b.reserved < r.held_units
                 OR h.hold_count <> 1 OR COALESCE(e.hold_count, 0) <> 1
                 OR e.held <> r.held_units OR b.scope <> 'general'
                 OR r.status <> 'processing'
            THEN 'manual_review' ELSE 'verify_original_receipt' END AS next_step
FROM commerce_refunds r
JOIN holds h ON h.order_id = r.order_id
LEFT JOIN commerce_orders o ON o.id = r.order_id
LEFT JOIN ai_wallet_buckets b ON b.user_id = r.user_id
 AND b.grant_key = 'commerce:' || o.order_no
LEFT JOIN evidence e ON e.bucket_id = b.id AND e.actor_id = r.user_id
WHERE r.held_units <> 0
ORDER BY r.id;
