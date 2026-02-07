# README-NOTES — Análisis de Logística Olist

> **ESTADO:** Bloque DP completado — Capa Processed
> **Última actualización:** 2026-02-01

---

## 1. KPIs Oficiales

| KPI | Fórmula |
|-----|---------|
| `end_to_end_days` | customer_date - purchase_timestamp |
| `approval_time_days` | approved_at - purchase_timestamp |
| `preparation_time_days` | carrier_date - approved_at |
| `shipping_time_days` | customer_date - carrier_date |

---

## 2. Bloque DP — Data Processed (Capa Limpia)

### Objetivo
Crear versiones limpias de TODAS las tablas en `data_processed/olist/` listas para SQL.

### Qué se limpia

| Regla | Qué hace |
|-------|----------|
| Columnas | snake_case, minúsculas, sin caracteres raros |
| Strings | strip(), "" → NaN |
| IDs | Convertidos a string (evita problemas de join) |
| Timestamps | Parseados a datetime |
| Duplicados | Eliminados en tablas 1:1, reportados en 1:N |

### Qué NO se toca

- No se eliminan filas sin justificación
- No se imputan valores inventados
- Tablas 1:N (payments, order_items) mantienen todas sus filas
- geolocation: no tiene llave única, no se deduplica

### Manejo de duplicados por tabla

| Tabla | Llave | Acción |
|-------|-------|--------|
| orders | order_id | Eliminar dup (keep=first) |
| customers | customer_id | Eliminar dup (keep=first) |
| products | product_id | Eliminar dup (keep=first) |
| sellers | seller_id | Eliminar dup (keep=first) |
| payments | (order_id, payment_sequential) | Solo reportar |
| order_items | (order_id, order_item_id) | Solo reportar |
| geolocation | - | No aplica |

### Outputs generados

```
data_processed/olist/
├── orders.csv
├── customers.csv
├── products.csv
├── sellers.csv
├── payments.csv
├── order_items.csv
├── reviews.csv
├── geolocation.csv
└── category_translation.csv

reports/
├── processed_qc_sources_summary.csv
├── processed_qc_fk_summary.csv
├── processed_qc_unique_values.csv
└── processed_qc_cardinality_summary.csv
```

---

## 3. Funciones — data_processed.py

| # | Función | Qué Hace |
|---|---------|----------|
| 1 | `discover_raw_csvs()` | Detecta CSVs en directorio |
| 2 | `load_tables()` | Carga todos los DataFrames |
| 3 | `standardize_columns()` | snake_case |
| 4 | `clean_strings()` | strip + "" → NaN |
| 5 | `convert_ids_to_string()` | IDs como texto |
| 6 | `convert_timestamps()` | Fechas a datetime |
| 7 | `handle_duplicates()` | Según tabla |
| 8 | `clean_table()` | Aplica todo |
| 9 | `build_processed_layer()` | Pipeline completo |
| 10 | `run_post_qc()` | QA post-procesamiento |
| 11 | `export_post_qc()` | Guarda CSVs de QC |
| 12 | `print_processed_summary()` | Resumen legible |

---

## 4. Checklist de Validación

### Bloques 1-4.6 ✅
- [x] KPIs, segmentaciones, QA de fuentes

### Bloque DP ✅
- [x] Todas las tablas procesadas
- [x] Exportadas a data_processed/olist/
- [x] QA post-procesamiento ejecutado
- [x] 4 CSVs de QC en reports/

### Listo para SQL
- [ ] Todas las tablas en data_processed/
- [ ] Llaves sin duplicados (excepto 1:N)
- [ ] FK coverage OK
- [ ] Timestamps como datetime

---

## 5. Próximos Pasos

1. [ ] Bloque 5: Visualizaciones
2. [ ] Migración a SQL







