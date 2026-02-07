-- ============================================================
-- 01_stg_views.sql
-- CAPA: STG (staging limpio)
-- OBJETIVO: Crear/rehacer las 9 views STG desde tablas raw (schema public)
-- DEPENDE DE: public.customers, public.orders, public.order_items, public.payments,
--            public.products, public.reviews, public.sellers, public.geolocation,
--            public.category_translation
-- NOTA: Este script debe correr sin depender de CTG.
-- ============================================================

-- STG 01: category_translation
-- Qué: normaliza nombres de categoría (pt → en) y limpia nulos/espacios
-- Validación esperada: SELECT COUNT(*) FROM stg.category_translation;  --> 71 aprox (según tu conteo)

CREATE OR REPLACE VIEW stg.category_translation AS
...;

create view category_translation(product_category_name, product_category_name_english) as
SELECT NULLIF(TRIM(BOTH FROM product_category_name), ''::text)         AS product_category_name,
       NULLIF(TRIM(BOTH FROM product_category_name_english), ''::text) AS product_category_name_english
FROM category_translation;

alter table category_translation
    owner to postgres;

-- STG 02: customers
CREATE OR REPLACE VIEW stg.customers AS
...;

create view customers (customer_id, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state) as
SELECT NULLIF(TRIM(BOTH FROM customer_id), ''::text)                AS customer_id,
       NULLIF(TRIM(BOTH FROM customer_unique_id), ''::text)         AS customer_unique_id,
       lpad(TRIM(BOTH FROM customer_zip_code_prefix), 5, '0'::text) AS customer_zip_code_prefix,
       NULLIF(TRIM(BOTH FROM customer_city), ''::text)              AS customer_city,
       NULLIF(TRIM(BOTH FROM customer_state), ''::text)             AS customer_state
FROM customers;

alter table customers
    owner to postgres;


-- STG 03: geolocation
CREATE OR REPLACE VIEW stg.geolocation AS
...;


create view geolocation
            (geolocation_zip_code_prefix, geolocation_lat, geolocation_lng, geolocation_city, geolocation_state) as
SELECT lpad(geolocation_zip_code_prefix::text, 5, '0'::text) AS geolocation_zip_code_prefix,
       geolocation_lat,
       CASE
           WHEN geolocation_lng IS NULL THEN NULL::double precision
           WHEN TRIM(BOTH FROM geolocation_lng) = ''::text THEN NULL::double precision
           WHEN TRIM(BOTH FROM geolocation_lng) ~ '^-?\d+(\.\d+)?$'::text
               THEN TRIM(BOTH FROM geolocation_lng)::double precision
           ELSE NULL::double precision
           END                                               AS geolocation_lng,
       NULLIF(TRIM(BOTH FROM geolocation_city), ''::text)    AS geolocation_city,
       NULLIF(TRIM(BOTH FROM geolocation_state), ''::text)   AS geolocation_state
FROM geolocation;

alter table geolocation
    owner to postgres;


-- STG 04: order_items
CREATE OR REPLACE VIEW stg.order_items AS
...;


create view order_items (order_id, order_item_id, product_id, seller_id, shipping_limit_ts, price, freight_value) as
SELECT NULLIF(TRIM(BOTH FROM order_id), ''::text)   AS order_id,
       order_item_id,
       NULLIF(TRIM(BOTH FROM product_id), ''::text) AS product_id,
       NULLIF(TRIM(BOTH FROM seller_id), ''::text)  AS seller_id,
       CASE
           WHEN shipping_limit_date IS NOT NULL AND TRIM(BOTH FROM shipping_limit_date) <> ''::text AND
                TRIM(BOTH FROM shipping_limit_date) ~ '^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$'::text
               THEN TRIM(BOTH FROM shipping_limit_date)::timestamp without time zone
           ELSE NULL::timestamp without time zone
           END                                      AS shipping_limit_ts,
       CASE
           WHEN price IS NOT NULL AND TRIM(BOTH FROM price) <> ''::text AND TRIM(BOTH FROM price) ~ '^\d+(\.\d+)?$'::text
               THEN TRIM(BOTH FROM price)::numeric
           ELSE NULL::numeric
           END                                      AS price,
       CASE
           WHEN freight_value IS NOT NULL AND TRIM(BOTH FROM freight_value) <> ''::text AND
                TRIM(BOTH FROM freight_value) ~ '^\d+(\.\d+)?$'::text THEN TRIM(BOTH FROM freight_value)::numeric
           ELSE NULL::numeric
           END                                      AS freight_value
FROM order_items;

alter table order_items
    owner to postgres;


-- STG 05: orders
CREATE OR REPLACE VIEW stg.orders AS
...;


create view orders
            (order_id, customer_id, order_status, order_purchase_ts, order_approved_ts, order_delivered_carrier_ts,
             order_delivered_customer_ts, order_estimated_delivery_ts)
as
SELECT NULLIF(TRIM(BOTH FROM order_id), ''::text)     AS order_id,
       NULLIF(TRIM(BOTH FROM customer_id), ''::text)  AS customer_id,
       NULLIF(TRIM(BOTH FROM order_status), ''::text) AS order_status,
       CASE
           WHEN order_purchase_timestamp IS NOT NULL AND TRIM(BOTH FROM order_purchase_timestamp) <> ''::text AND
                TRIM(BOTH FROM order_purchase_timestamp) ~
                '^\d{4}-\d{2}-\d{2}( \d{2}:\d{2}:\d{2}(\.\d+)?( ?[+-]\d{2}(:?\d{2})?)?)?$'::text
               THEN TRIM(BOTH FROM order_purchase_timestamp)::timestamp without time zone
           ELSE NULL::timestamp without time zone
           END                                        AS order_purchase_ts,
       CASE
           WHEN order_approved_at IS NOT NULL AND TRIM(BOTH FROM order_approved_at) <> ''::text AND
                TRIM(BOTH FROM order_approved_at) ~
                '^\d{4}-\d{2}-\d{2}( \d{2}:\d{2}:\d{2}(\.\d+)?( ?[+-]\d{2}(:?\d{2})?)?)?$'::text
               THEN TRIM(BOTH FROM order_approved_at)::timestamp without time zone
           ELSE NULL::timestamp without time zone
           END                                        AS order_approved_ts,
       CASE
           WHEN order_delivered_carrier_date IS NOT NULL AND
                TRIM(BOTH FROM order_delivered_carrier_date) <> ''::text AND
                TRIM(BOTH FROM order_delivered_carrier_date) ~
                '^\d{4}-\d{2}-\d{2}( \d{2}:\d{2}:\d{2}(\.\d+)?( ?[+-]\d{2}(:?\d{2})?)?)?$'::text
               THEN TRIM(BOTH FROM order_delivered_carrier_date)::timestamp without time zone
           ELSE NULL::timestamp without time zone
           END                                        AS order_delivered_carrier_ts,
       CASE
           WHEN order_delivered_customer_date IS NOT NULL AND
                TRIM(BOTH FROM order_delivered_customer_date) <> ''::text AND
                TRIM(BOTH FROM order_delivered_customer_date) ~
                '^\d{4}-\d{2}-\d{2}( \d{2}:\d{2}:\d{2}(\.\d+)?( ?[+-]\d{2}(:?\d{2})?)?)?$'::text
               THEN TRIM(BOTH FROM order_delivered_customer_date)::timestamp without time zone
           ELSE NULL::timestamp without time zone
           END                                        AS order_delivered_customer_ts,
       CASE
           WHEN order_estimated_delivery_date IS NOT NULL AND
                TRIM(BOTH FROM order_estimated_delivery_date) <> ''::text AND
                TRIM(BOTH FROM order_estimated_delivery_date) ~
                '^\d{4}-\d{2}-\d{2}( \d{2}:\d{2}:\d{2}(\.\d+)?( ?[+-]\d{2}(:?\d{2})?)?)?$'::text
               THEN TRIM(BOTH FROM order_estimated_delivery_date)::timestamp without time zone
           ELSE NULL::timestamp without time zone
           END                                        AS order_estimated_delivery_ts
FROM orders;

alter table orders
    owner to postgres;



-- STG 06: payments
CREATE OR REPLACE VIEW stg.payments AS
...;


create view payments (order_id, payment_sequential, payment_type, payment_installments, payment_value) as
SELECT NULLIF(TRIM(BOTH FROM order_id), ''::text)     AS order_id,
       CASE
           WHEN payment_sequential IS NOT NULL AND TRIM(BOTH FROM payment_sequential) <> ''::text AND
                TRIM(BOTH FROM payment_sequential) ~ '^\d+$'::text THEN TRIM(BOTH FROM payment_sequential)::integer
           ELSE NULL::integer
           END                                        AS payment_sequential,
       NULLIF(TRIM(BOTH FROM payment_type), ''::text) AS payment_type,
       CASE
           WHEN payment_installments IS NOT NULL AND TRIM(BOTH FROM payment_installments) <> ''::text AND
                TRIM(BOTH FROM payment_installments) ~ '^\d+$'::text THEN TRIM(BOTH FROM payment_installments)::integer
           ELSE NULL::integer
           END                                        AS payment_installments,
       CASE
           WHEN payment_value IS NOT NULL AND TRIM(BOTH FROM payment_value) <> ''::text AND
                TRIM(BOTH FROM payment_value) ~ '^\d+(\.\d+)?$'::text THEN TRIM(BOTH FROM payment_value)::numeric
           ELSE NULL::numeric
           END                                        AS payment_value
FROM payments;

alter table payments
    owner to postgres;


-- STG 07: products
CREATE OR REPLACE VIEW stg.products AS
...;


create view products
            (product_id, product_category_name, product_name_lenght, product_description_lenght, product_photos_qty,
             product_weight_g, product_length_cm, product_height_cm, product_width_cm)
as
SELECT NULLIF(TRIM(BOTH FROM product_id), ''::text)            AS product_id,
       NULLIF(TRIM(BOTH FROM product_category_name), ''::text) AS product_category_name,
       CASE
           WHEN product_name_lenght IS NOT NULL AND TRIM(BOTH FROM product_name_lenght) <> ''::text AND
                TRIM(BOTH FROM product_name_lenght) ~ '^\d+$'::text THEN TRIM(BOTH FROM product_name_lenght)::integer
           ELSE NULL::integer
           END                                                 AS product_name_lenght,
       CASE
           WHEN product_description_lenght IS NOT NULL AND TRIM(BOTH FROM product_description_lenght) <> ''::text AND
                TRIM(BOTH FROM product_description_lenght) ~ '^\d+$'::text
               THEN TRIM(BOTH FROM product_description_lenght)::integer
           ELSE NULL::integer
           END                                                 AS product_description_lenght,
       CASE
           WHEN product_photos_qty IS NOT NULL AND TRIM(BOTH FROM product_photos_qty) <> ''::text AND
                TRIM(BOTH FROM product_photos_qty) ~ '^\d+$'::text THEN TRIM(BOTH FROM product_photos_qty)::integer
           ELSE NULL::integer
           END                                                 AS product_photos_qty,
       CASE
           WHEN product_weight_g IS NOT NULL AND TRIM(BOTH FROM product_weight_g) <> ''::text AND
                TRIM(BOTH FROM product_weight_g) ~ '^\d+(\.\d+)?$'::text THEN TRIM(BOTH FROM product_weight_g)::numeric
           ELSE NULL::numeric
           END                                                 AS product_weight_g,
       CASE
           WHEN product_length_cm IS NOT NULL AND TRIM(BOTH FROM product_length_cm) <> ''::text AND
                TRIM(BOTH FROM product_length_cm) ~ '^\d+(\.\d+)?$'::text THEN TRIM(BOTH FROM product_length_cm)::numeric
           ELSE NULL::numeric
           END                                                 AS product_length_cm,
       CASE
           WHEN product_height_cm IS NOT NULL AND TRIM(BOTH FROM product_height_cm) <> ''::text AND
                TRIM(BOTH FROM product_height_cm) ~ '^\d+(\.\d+)?$'::text THEN TRIM(BOTH FROM product_height_cm)::numeric
           ELSE NULL::numeric
           END                                                 AS product_height_cm,
       CASE
           WHEN product_width_cm IS NOT NULL AND TRIM(BOTH FROM product_width_cm) <> ''::text AND
                TRIM(BOTH FROM product_width_cm) ~ '^\d+(\.\d+)?$'::text THEN TRIM(BOTH FROM product_width_cm)::numeric
           ELSE NULL::numeric
           END                                                 AS product_width_cm
FROM products;

alter table products
    owner to postgres;


-- STG 08: reviews
CREATE OR REPLACE VIEW stg.reviews AS
...;


create view reviews
            (review_id, order_id, review_score, review_comment_title, review_comment_message, review_creation_ts,
             review_answer_ts) as
SELECT NULLIF(TRIM(BOTH FROM review_id), ''::text)              AS review_id,
       NULLIF(TRIM(BOTH FROM order_id), ''::text)               AS order_id,
       CASE
           WHEN review_score IS NOT NULL AND TRIM(BOTH FROM review_score::text) <> ''::text AND
                TRIM(BOTH FROM review_score::text) ~ '^\d+$'::text THEN TRIM(BOTH FROM review_score::text)::integer
           ELSE NULL::integer
           END                                                  AS review_score,
       NULLIF(TRIM(BOTH FROM review_comment_title), ''::text)   AS review_comment_title,
       NULLIF(TRIM(BOTH FROM review_comment_message), ''::text) AS review_comment_message,
       CASE
           WHEN review_creation_date IS NOT NULL AND TRIM(BOTH FROM review_creation_date) <> ''::text AND
                TRIM(BOTH FROM review_creation_date) ~
                '^\d{4}-\d{2}-\d{2}( \d{2}:\d{2}:\d{2}(\.\d+)?( ?[+-]\d{2}(:?\d{2})?)?)?$'::text
               THEN TRIM(BOTH FROM review_creation_date)::timestamp without time zone
           ELSE NULL::timestamp without time zone
           END                                                  AS review_creation_ts,
       CASE
           WHEN review_answer_timestamp IS NOT NULL AND TRIM(BOTH FROM review_answer_timestamp) <> ''::text AND
                TRIM(BOTH FROM review_answer_timestamp) ~
                '^\d{4}-\d{2}-\d{2}( \d{2}:\d{2}:\d{2}(\.\d+)?( ?[+-]\d{2}(:?\d{2})?)?)?$'::text
               THEN TRIM(BOTH FROM review_answer_timestamp)::timestamp without time zone
           ELSE NULL::timestamp without time zone
           END                                                  AS review_answer_ts
FROM reviews;

alter table reviews
    owner to postgres;


-- STG 09: sellers
CREATE OR REPLACE VIEW stg.sellers AS
...;


create view sellers(seller_id, seller_zip_code_prefix, seller_city, seller_state) as
SELECT NULLIF(TRIM(BOTH FROM seller_id), ''::text)                AS seller_id,
       lpad(TRIM(BOTH FROM seller_zip_code_prefix), 5, '0'::text) AS seller_zip_code_prefix,
       NULLIF(TRIM(BOTH FROM seller_city), ''::text)              AS seller_city,
       NULLIF(TRIM(BOTH FROM seller_state), ''::text)             AS seller_state
FROM sellers;

alter table sellers
    owner to postgres;







