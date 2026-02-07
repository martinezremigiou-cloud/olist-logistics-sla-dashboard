-- ============================================================
-- 02_ctg_dims_facts.sql
-- CAPA: CTG (consumo listo - modelo estrella base)
-- OBJETIVO: Construir dimensiones y hechos desde STG.
-- ENTRADAS: stg.*
-- SALIDAS: ctg.dim_* y ctg.fact_*
-- ORDEN: dims primero, luego facts
-- VALIDACIÓN ESPERADA (se hace en 04): null keys=0, dup keys=0, orphan=0
-- ============================================================

-- CTG FACTS
-- 1) ctg.fact_order_items
create view fact_order_items
            (order_id, order_item_id, product_id, seller_id, shipping_limit_ts, price, freight_value) as
SELECT order_id,
       order_item_id,
       product_id,
       seller_id,
       shipping_limit_ts,
       price,
       freight_value
FROM stg.order_items;

alter table fact_order_items
    owner to postgres;

-- 2) ctg.fact_orders
create view fact_orders
            (order_id, customer_id, order_status, order_purchase_ts, order_approved_ts, order_delivered_carrier_ts,
             order_delivered_customer_ts, order_estimated_delivery_ts)
as
SELECT order_id,
       customer_id,
       order_status,
       order_purchase_ts,
       order_approved_ts,
       order_delivered_carrier_ts,
       order_delivered_customer_ts,
       order_estimated_delivery_ts
FROM stg.orders;

alter table fact_orders
    owner to postgres;

-- 3) ctg.fact_payments
create view fact_payments (order_id, payment_sequential, payment_type, payment_installments, payment_value) as
SELECT order_id,
       payment_sequential,
       payment_type,
       payment_installments,
       payment_value
FROM stg.payments;

alter table fact_payments
    owner to postgres;

-- 4) ctg.fact_reviews
create view fact_reviews
            (review_id, order_id, review_score, review_comment_title, review_comment_message, review_creation_ts,
             review_answer_ts) as
SELECT review_id,
       order_id,
       review_score,
       review_comment_title,
       review_comment_message,
       review_creation_ts,
       review_answer_ts
FROM stg.reviews;

alter table fact_reviews
    owner to postgres;



-- CTG DIMS
-- 1) ctg.dim_category
create view dim_category(product_category_name, product_category_name_english) as
SELECT DISTINCT product_category_name,
                product_category_name_english
FROM stg.category_translation;

alter table dim_category
    owner to postgres;

-- 2) ctg.dim_customers
create view dim_customers (customer_id, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state) as
SELECT DISTINCT customer_id,
                customer_unique_id,
                customer_zip_code_prefix,
                customer_city,
                customer_state
FROM stg.customers;

alter table dim_customers
    owner to postgres;    

-- 3) ctg.dim_geolocation
create view dim_geolocation
            (geolocation_zip_code_prefix, geolocation_lat, geolocation_lng, geolocation_city, geolocation_state) as
SELECT geolocation_zip_code_prefix,
       geolocation_lat,
       geolocation_lng,
       geolocation_city,
       geolocation_state
FROM stg.geolocation;

alter table dim_geolocation
    owner to postgres;

-- 4) ctg.dim_products
create view dim_products
            (product_id, product_category_name, product_name_lenght, product_description_lenght, product_photos_qty,
             product_weight_g, product_length_cm, product_height_cm, product_width_cm)
as
SELECT DISTINCT product_id,
                product_category_name,
                product_name_lenght,
                product_description_lenght,
                product_photos_qty,
                product_weight_g,
                product_length_cm,
                product_height_cm,
                product_width_cm
FROM stg.products;

alter table dim_products
    owner to postgres;

-- 5) ctg.dim_sellers
create view dim_sellers(seller_id, seller_zip_code_prefix, seller_city, seller_state) as
SELECT DISTINCT seller_id,
                seller_zip_code_prefix,
                seller_city,
                seller_state
FROM stg.sellers;

alter table dim_sellers
    owner to postgres;