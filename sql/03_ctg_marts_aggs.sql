-- ============================================================
-- 03_ctg_marts_aggs.sql
-- CAPA: CTG (marts y agregados listos para Power BI)
-- OBJETIVO: KPIs SLA + cola larga + segmentaciones (estado, categoría, pagos).
-- ENTRADAS: ctg.dim_* / ctg.fact_*
-- SALIDAS: ctg.mart_* y ctg.agg_*
-- NOTA: CAP P99 es SOLO visual (no altera el valor real).
-- ============================================================


-- AGGREGADOS (para visual rápido en Power BI)

-- 1) ctg.agg_payment_mix
create view agg_payment_mix(payment_type, total_payment_value, orders_count, late_rate) as
SELECT payment_type_primary                                                           AS payment_type,
       sum(payment_value_total)                                                       AS total_payment_value,
       count(*)                                                                       AS orders_count,
       count(*) FILTER (WHERE is_late = true)::numeric / NULLIF(count(*), 0)::numeric AS late_rate
FROM ctg.mart_logistics_orders
GROUP BY payment_type_primary;

alter table agg_payment_mix
    owner to postgres;

-- 2) ctg.agg_sla_by_category
 create view agg_sla_by_category(product_category_name_english, items_count, late_rate, p95_late_delay) as
SELECT product_category_name_english,
       count(*)                                                                                                       AS items_count,
       count(DISTINCT order_id) FILTER (WHERE is_late = true)::numeric /
       NULLIF(count(DISTINCT order_id), 0)::numeric                                                                   AS late_rate,
       percentile_cont(0.95::double precision)
       WITHIN GROUP (ORDER BY (late_delay_days::double precision))                                                    AS p95_late_delay
FROM ctg.mart_logistics_order_items
GROUP BY product_category_name_english;

alter table agg_sla_by_category
    owner to postgres;

-- 3) ctg.agg_sla_by_state_month
create view agg_sla_by_state_month
            (customer_state, purchase_month, delivered_count, late_rate, p95_delivery, p95_late_delay) as
SELECT customer_state,
       date_trunc('month'::text, purchase_ts)                                                                 AS purchase_month,
       count(*) FILTER (WHERE is_delivered = true)                                                            AS delivered_count,
       count(*) FILTER (WHERE is_delivered = true AND is_late = true)::numeric /
       NULLIF(count(*) FILTER (WHERE is_delivered = true), 0)::numeric                                        AS late_rate,
       percentile_cont(0.95::double precision)
       WITHIN GROUP (ORDER BY (delivery_time_days::double precision))                                         AS p95_delivery,
       percentile_cont(0.95::double precision)
       WITHIN GROUP (ORDER BY (late_delay_days::double precision))                                            AS p95_late_delay
FROM ctg.mart_logistics_orders
GROUP BY customer_state, (date_trunc('month'::text, purchase_ts));

alter table agg_sla_by_state_month
    owner to postgres;

-- 4) ctg.agg_sla_overview
create view agg_sla_overview
            (delivered_count, late_count, late_rate, p90_delivery, p95_delivery, p95_late_delay, p99_late_delay,
             outlier_rate_delivery)
as
SELECT count(*) FILTER (WHERE is_delivered = true)                                                            AS delivered_count,
       count(*) FILTER (WHERE is_delivered = true AND is_late = true)                                         AS late_count,
       count(*) FILTER (WHERE is_delivered = true AND is_late = true)::numeric /
       NULLIF(count(*) FILTER (WHERE is_delivered = true), 0)::numeric                                        AS late_rate,
       percentile_cont(0.90::double precision)
       WITHIN GROUP (ORDER BY (delivery_time_days::double precision))                                         AS p90_delivery,
       percentile_cont(0.95::double precision)
       WITHIN GROUP (ORDER BY (delivery_time_days::double precision))                                         AS p95_delivery,
       percentile_cont(0.95::double precision)
       WITHIN GROUP (ORDER BY (late_delay_days::double precision))                                            AS p95_late_delay,
       percentile_cont(0.99::double precision)
       WITHIN GROUP (ORDER BY (late_delay_days::double precision))                                            AS p99_late_delay,
       (SELECT mart_sla_thresholds.outlier_rate_delivery
        FROM ctg.mart_sla_thresholds)                                                                         AS outlier_rate_delivery
FROM ctg.mart_logistics_orders
WHERE is_delivered = true;

alter table agg_sla_overview
    owner to postgres;


-- MARTS

-- 1) ctg.mart_logistics_order_items
create view mart_logistics_order_items
            (order_id, order_item_id, product_id, seller_id, price, freight_value, delivery_time_days, is_late,
             late_delay_days, late_delay_days_capped_p99, product_category_name, product_category_name_english,
             seller_city, seller_state, seller_zip_code_prefix)
as
SELECT foi.order_id,
       foi.order_item_id,
       foi.product_id,
       foi.seller_id,
       foi.price,
       foi.freight_value,
       mlo.delivery_time_days,
       mlo.is_late,
       mlo.late_delay_days,
       mlo.late_delay_days_capped_p99,
       dp.product_category_name,
       dc.product_category_name_english,
       ds.seller_city,
       ds.seller_state,
       ds.seller_zip_code_prefix
FROM ctg.fact_order_items foi
         LEFT JOIN ctg.mart_logistics_orders mlo ON foi.order_id = mlo.order_id
         LEFT JOIN ctg.dim_products dp ON foi.product_id = dp.product_id
         LEFT JOIN ctg.dim_category dc ON dp.product_category_name = dc.product_category_name
         LEFT JOIN ctg.dim_sellers ds ON foi.seller_id = ds.seller_id;

alter table mart_logistics_order_items
    owner to postgres;


-- 2) ctg.mart_logistics_orders
create view mart_logistics_orders
            (order_id, customer_id, order_status, is_delivered, purchase_ts, delivered_customer_ts,
             estimated_delivery_ts, delivery_time_days, delay_days_signed, is_late, late_delay_days,
             late_delay_days_capped_p99, customer_city, customer_state, customer_zip_code_prefix, customer_lat,
             customer_lng, payment_value_total, payment_installments_max, payment_type_primary, review_score_avg)
as
SELECT b.order_id,
       b.customer_id,
       b.order_status,
       b.is_delivered,
       b.purchase_ts,
       b.delivered_customer_ts,
       b.estimated_delivery_ts,
       b.delivery_time_days,
       b.delay_days_signed,
       b.is_late,
       b.late_delay_days,
       CASE
           WHEN b.late_delay_days IS NOT NULL THEN LEAST(b.late_delay_days::double precision, t.cap_p99_late_delay)::numeric
           ELSE NULL::numeric
           END AS late_delay_days_capped_p99,
       b.customer_city,
       b.customer_state,
       b.customer_zip_code_prefix,
       b.customer_lat,
       b.customer_lng,
       b.payment_value_total,
       b.payment_installments_max,
       b.payment_type_primary,
       b.review_score_avg
FROM ctg.mart_logistics_orders_base b
         CROSS JOIN ctg.mart_sla_thresholds t;

alter table mart_logistics_orders
    owner to postgres;


-- 3) ctg.mart_logistics_orders_base
create view mart_logistics_orders_base
            (order_id, customer_id, order_status, is_delivered, purchase_ts, delivered_customer_ts,
             estimated_delivery_ts, delivery_time_days, delay_days_signed, is_late, late_delay_days, customer_city,
             customer_state, customer_zip_code_prefix, customer_lat, customer_lng, payment_value_total,
             payment_installments_max, payment_type_primary, review_score_avg)
as
WITH orders_base AS (SELECT fo.order_id,
                            fo.customer_id,
                            fo.order_status,
                            fo.order_purchase_ts           AS purchase_ts,
                            fo.order_delivered_customer_ts AS delivered_customer_ts,
                            fo.order_estimated_delivery_ts AS estimated_delivery_ts
                     FROM ctg.fact_orders fo),
     payments_agg AS (SELECT fp.order_id,
                             sum(fp.payment_value)                                                     AS payment_value_total,
                             max(fp.payment_installments)                                              AS payment_installments_max,
                             (array_agg(fp.payment_type ORDER BY fp.payment_value DESC NULLS LAST))[1] AS payment_type_primary
                      FROM ctg.fact_payments fp
                      GROUP BY fp.order_id),
     reviews_agg AS (SELECT fr.order_id,
                            avg(fr.review_score) AS review_score_avg
                     FROM ctg.fact_reviews fr
                     GROUP BY fr.order_id),
     geo_dedup AS (SELECT dim_geolocation.geolocation_zip_code_prefix,
                          avg(dim_geolocation.geolocation_lat)   AS customer_lat,
                          avg(dim_geolocation.geolocation_lng)   AS customer_lng,
                          max(dim_geolocation.geolocation_city)  AS geolocation_city,
                          max(dim_geolocation.geolocation_state) AS geolocation_state
                   FROM ctg.dim_geolocation
                   GROUP BY dim_geolocation.geolocation_zip_code_prefix)
SELECT ob.order_id,
       ob.customer_id,
       ob.order_status,
       ob.delivered_customer_ts IS NOT NULL AS is_delivered,
       ob.purchase_ts,
       ob.delivered_customer_ts,
       ob.estimated_delivery_ts,
       CASE
           WHEN ob.delivered_customer_ts IS NOT NULL AND ob.purchase_ts IS NOT NULL
               THEN EXTRACT(epoch FROM ob.delivered_customer_ts - ob.purchase_ts) / 86400.0
           ELSE NULL::numeric
           END                              AS delivery_time_days,
       CASE
           WHEN ob.delivered_customer_ts IS NOT NULL AND ob.estimated_delivery_ts IS NOT NULL THEN
               EXTRACT(epoch FROM ob.delivered_customer_ts - ob.estimated_delivery_ts) / 86400.0
           ELSE NULL::numeric
           END                              AS delay_days_signed,
       CASE
           WHEN ob.delivered_customer_ts IS NOT NULL AND ob.estimated_delivery_ts IS NOT NULL AND
                ob.delivered_customer_ts > ob.estimated_delivery_ts THEN true
           ELSE false
           END                              AS is_late,
       CASE
           WHEN ob.delivered_customer_ts IS NOT NULL AND ob.estimated_delivery_ts IS NOT NULL THEN GREATEST(
                   EXTRACT(epoch FROM ob.delivered_customer_ts - ob.estimated_delivery_ts) / 86400.0, 0::numeric)
           ELSE NULL::numeric
           END                              AS late_delay_days,
       dc.customer_city,
       dc.customer_state,
       dc.customer_zip_code_prefix,
       gd.customer_lat,
       gd.customer_lng,
       pa.payment_value_total,
       pa.payment_installments_max,
       pa.payment_type_primary,
       ra.review_score_avg
FROM orders_base ob
         LEFT JOIN ctg.dim_customers dc ON ob.customer_id = dc.customer_id
         LEFT JOIN geo_dedup gd ON dc.customer_zip_code_prefix = gd.geolocation_zip_code_prefix
         LEFT JOIN payments_agg pa ON ob.order_id = pa.order_id
         LEFT JOIN reviews_agg ra ON ob.order_id = ra.order_id;

alter table mart_logistics_orders_base
    owner to postgres;


-- 4) ctg.mart_sla_thresholds
create view mart_sla_thresholds
            (p25_delivery, p50_delivery, p75_delivery, p90_delivery, p95_delivery, p99_delivery, iqr_delivery,
             upper_fence_delivery, outlier_count_delivery, outlier_rate_delivery, late_count, delivered_count,
             late_rate, p50_late_delay, p90_late_delay, p95_late_delay, p99_late_delay, cap_p99_late_delay)
as
WITH delivered AS (SELECT mart_logistics_orders_base.delivery_time_days
                   FROM ctg.mart_logistics_orders_base
                   WHERE mart_logistics_orders_base.is_delivered = true
                     AND mart_logistics_orders_base.delivery_time_days IS NOT NULL),
     delivery_thresholds
         AS (SELECT percentile_cont(0.25::double precision)
                    WITHIN GROUP (ORDER BY (delivered.delivery_time_days::double precision)) AS p25_delivery,
                    percentile_cont(0.50::double precision)
                    WITHIN GROUP (ORDER BY (delivered.delivery_time_days::double precision)) AS p50_delivery,
                    percentile_cont(0.75::double precision)
                    WITHIN GROUP (ORDER BY (delivered.delivery_time_days::double precision)) AS p75_delivery,
                    percentile_cont(0.90::double precision)
                    WITHIN GROUP (ORDER BY (delivered.delivery_time_days::double precision)) AS p90_delivery,
                    percentile_cont(0.95::double precision)
                    WITHIN GROUP (ORDER BY (delivered.delivery_time_days::double precision)) AS p95_delivery,
                    percentile_cont(0.99::double precision)
                    WITHIN GROUP (ORDER BY (delivered.delivery_time_days::double precision)) AS p99_delivery
             FROM delivered),
     delivery_calc AS (SELECT t.p25_delivery,
                              t.p50_delivery,
                              t.p75_delivery,
                              t.p90_delivery,
                              t.p95_delivery,
                              t.p99_delivery,
                              t.p75_delivery - t.p25_delivery                                            AS iqr_delivery,
                              t.p75_delivery + 1.5::double precision *
                                               (t.p75_delivery - t.p25_delivery)                         AS upper_fence_delivery
                       FROM delivery_thresholds t),
     delivery_outliers AS (SELECT count(*) AS outlier_count_delivery
                           FROM delivered d
                                    CROSS JOIN delivery_calc c_1
                           WHERE d.delivery_time_days::double precision > c_1.upper_fence_delivery),
     delivered_count AS (SELECT count(*) AS delivered_count
                         FROM delivered),
     late AS (SELECT mart_logistics_orders_base.late_delay_days
              FROM ctg.mart_logistics_orders_base
              WHERE mart_logistics_orders_base.is_delivered = true
                AND mart_logistics_orders_base.is_late = true
                AND mart_logistics_orders_base.late_delay_days IS NOT NULL),
     late_thresholds
         AS (SELECT percentile_cont(0.50::double precision)
                    WITHIN GROUP (ORDER BY (late.late_delay_days::double precision)) AS p50_late_delay,
                    percentile_cont(0.90::double precision)
                    WITHIN GROUP (ORDER BY (late.late_delay_days::double precision)) AS p90_late_delay,
                    percentile_cont(0.95::double precision)
                    WITHIN GROUP (ORDER BY (late.late_delay_days::double precision)) AS p95_late_delay,
                    percentile_cont(0.99::double precision)
                    WITHIN GROUP (ORDER BY (late.late_delay_days::double precision)) AS p99_late_delay,
                    percentile_cont(0.99::double precision)
                    WITHIN GROUP (ORDER BY (late.late_delay_days::double precision)) AS cap_p99_late_delay
             FROM late),
     late_count AS (SELECT count(*) AS late_count
                    FROM late)
SELECT c.p25_delivery,
       c.p50_delivery,
       c.p75_delivery,
       c.p90_delivery,
       c.p95_delivery,
       c.p99_delivery,
       c.iqr_delivery,
       c.upper_fence_delivery,
       o.outlier_count_delivery,
       o.outlier_count_delivery::numeric / NULLIF(dc.delivered_count, 0)::numeric AS outlier_rate_delivery,
       lc.late_count,
       dc.delivered_count,
       lc.late_count::numeric / NULLIF(dc.delivered_count, 0)::numeric            AS late_rate,
       lt.p50_late_delay,
       lt.p90_late_delay,
       lt.p95_late_delay,
       lt.p99_late_delay,
       lt.cap_p99_late_delay
FROM delivery_calc c
         CROSS JOIN delivery_outliers o
         CROSS JOIN delivered_count dc
         CROSS JOIN late_thresholds lt
         CROSS JOIN late_count lc;

alter table mart_sla_thresholds
    owner to postgres;