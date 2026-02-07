-- ============================================================
-- 04_ctg_validations.sql
-- CAPA: VALIDACIONES (post-ejecución de 01,02,03)
-- OBJETIVO: Confirmar calidad, integridad y consistencia antes de Power BI.
-- IMPORTANTE: No crea datos; solo verifica (SELECTs).
-- ============================================================

-- -----------------------------
-- V0) Sanity: ¿en qué DB estoy?
-- -----------------------------
SELECT current_database() AS db, now() AS run_ts;

-- -----------------------------
-- V1) Conteos rápidos (existencia + filas)
-- -----------------------------
SELECT 'public.customers' AS obj, COUNT(*) AS n FROM public.customers
UNION ALL SELECT 'public.orders', COUNT(*) FROM public.orders
UNION ALL SELECT 'public.order_items', COUNT(*) FROM public.order_items
UNION ALL SELECT 'public.payments', COUNT(*) FROM public.payments
UNION ALL SELECT 'public.products', COUNT(*) FROM public.products
UNION ALL SELECT 'public.reviews', COUNT(*) FROM public.reviews
UNION ALL SELECT 'public.sellers', COUNT(*) FROM public.sellers
UNION ALL SELECT 'public.geolocation', COUNT(*) FROM public.geolocation
UNION ALL SELECT 'public.category_translation', COUNT(*) FROM public.category_translation;

-- STG (9 vistas)
SELECT 'stg.customers' AS obj, COUNT(*) AS n FROM stg.customers
UNION ALL SELECT 'stg.orders', COUNT(*) FROM stg.orders
UNION ALL SELECT 'stg.order_items', COUNT(*) FROM stg.order_items
UNION ALL SELECT 'stg.payments', COUNT(*) FROM stg.payments
UNION ALL SELECT 'stg.products', COUNT(*) FROM stg.products
UNION ALL SELECT 'stg.reviews', COUNT(*) FROM stg.reviews
UNION ALL SELECT 'stg.sellers', COUNT(*) FROM stg.sellers
UNION ALL SELECT 'stg.geolocation', COUNT(*) FROM stg.geolocation
UNION ALL SELECT 'stg.category_translation', COUNT(*) FROM stg.category_translation;

-- MARTS / AGGS principales (lo que usará Power BI)
SELECT 'ctg.mart_logistics_orders' AS obj, COUNT(*) AS n FROM ctg.mart_logistics_orders
UNION ALL SELECT 'ctg.mart_logistics_order_items', COUNT(*) FROM ctg.mart_logistics_order_items
UNION ALL SELECT 'ctg.mart_sla_thresholds', COUNT(*) FROM ctg.mart_sla_thresholds
UNION ALL SELECT 'ctg.agg_sla_overview', COUNT(*) FROM ctg.agg_sla_overview
UNION ALL SELECT 'ctg.agg_sla_by_state_month', COUNT(*) FROM ctg.agg_sla_by_state_month
UNION ALL SELECT 'ctg.agg_sla_by_category', COUNT(*) FROM ctg.agg_sla_by_category
UNION ALL SELECT 'ctg.agg_payment_mix', COUNT(*) FROM ctg.agg_payment_mix;

-- -----------------------------
-- V2) Unicidad de llaves (reglas de oro)
-- -----------------------------

-- MART 1: 1 fila por order_id
SELECT
  COUNT(*) AS rows_total,
  COUNT(DISTINCT order_id) AS distinct_order_id,
  (COUNT(*) - COUNT(DISTINCT order_id)) AS duplicated_rows_estimate
FROM ctg.mart_logistics_orders;

-- MART 3: 1 fila por (order_id, order_item_id)
SELECT
  COUNT(*) AS rows_total,
  COUNT(DISTINCT (order_id, order_item_id)) AS distinct_pk,
  (COUNT(*) - COUNT(DISTINCT (order_id, order_item_id))) AS duplicated_rows_estimate
FROM ctg.mart_logistics_order_items;

-- Si quieres ver duplicados reales (debería dar 0 filas)
SELECT order_id, COUNT(*) AS n
FROM ctg.mart_logistics_orders
GROUP BY order_id
HAVING COUNT(*) > 1;

-- -----------------------------
-- V3) Nulos críticos (llaves y campos base)
-- -----------------------------
SELECT
  COUNT(*) FILTER (WHERE order_id IS NULL) AS null_order_id,
  COUNT(*) FILTER (WHERE customer_id IS NULL) AS null_customer_id
FROM ctg.mart_logistics_orders;

SELECT
  COUNT(*) FILTER (WHERE order_id IS NULL) AS null_order_id,
  COUNT(*) FILTER (WHERE order_item_id IS NULL) AS null_order_item_id
FROM ctg.mart_logistics_order_items;

-- -----------------------------
-- V4) Checks de negocio: delivered / late
-- -----------------------------
SELECT
  COUNT(*) FILTER (WHERE is_delivered) AS delivered_rows,
  COUNT(*) FILTER (WHERE is_delivered AND is_late) AS late_rows,
  (COUNT(*) FILTER (WHERE is_delivered AND is_late))::numeric
    / NULLIF(COUNT(*) FILTER (WHERE is_delivered), 0) AS late_rate
FROM ctg.mart_logistics_orders;

-- -----------------------------
-- V5) SLA thresholds (percentiles + outliers) — “tabla de referencia”
-- -----------------------------
SELECT *
FROM ctg.mart_sla_thresholds;

-- -----------------------------
-- V6) Validación CAP P99 (cola larga)
--     - Verifica que el cap exista
--     - Verifica máximos raw vs capped
--     - Cuántas filas quedaron “capadas”
-- -----------------------------
WITH cap AS (
  SELECT cap_p99_late_delay::numeric AS cap_p99
  FROM ctg.mart_sla_thresholds
),
late AS (
  SELECT
    late_delay_days::numeric AS raw_late,
    late_delay_days_capped_p99::numeric AS capped_late
  FROM ctg.mart_logistics_orders
  WHERE is_delivered = TRUE
    AND is_late = TRUE
    AND late_delay_days IS NOT NULL
    AND late_delay_days_capped_p99 IS NOT NULL
)
SELECT
  (SELECT cap_p99 FROM cap) AS cap_p99,
  MAX(raw_late) AS max_raw_late,
  MAX(capped_late) AS max_capped_late,
  COUNT(*) FILTER (WHERE raw_late > capped_late) AS n_capped_rows,
  COUNT(*) FILTER (WHERE capped_late > (SELECT cap_p99 FROM cap) + 1e-9) AS n_capped_above_cap
FROM late;


