# Olist Logistics — SLA Dashboard (SQL + Python + Power BI)

> **Objetivo:** Analizar el desempeño logístico de entregas (SLA) en el dataset **Olist** y construir un **dashboard ejecutivo** (Power BI) con KPIs accionables, segmentación y geografía.

---

## 1) Resumen ejecutivo (para reclutadores)

Este proyecto implementa un flujo profesional **end-to-end**:

- **SQL (PostgreSQL):** modelo tipo estrella (staging → curated → marts), vistas y tablas para analítica.
- **Python (pandas):** limpieza, validación de calidad, cálculo de KPIs logísticos, exports y evidencia.
- **Power BI:** modelo limpio, tabla calendario, medidas DAX, visuales por página (Executive / Geo / Drivers).

El resultado final es un **panel SLA** para entender:
- ¿Qué tan rápido se entrega?
- ¿Qué proporción llega tarde?
- ¿Dónde se concentra el problema (estados/zonas)?
- ¿Qué categorías/pagos se asocian a mayor riesgo?

> Nota: Durante el desarrollo se usó puntualmente **IA asistida (agente)** para acelerar documentación, estructura de módulos y checks; **la lógica y las validaciones fueron confirmadas con datos y resultados medibles**.

---

## 2) Problema de negocio

En e-commerce, los retrasos logísticos impactan:
- Satisfacción del cliente (NPS/CSAT)
- Devoluciones y reclamos
- Costos (reenvíos, soporte)
- Reputación de marca

**Necesidad:** un tablero que permita monitorear SLA y descubrir “drivers” (geografía, categoría, método de pago), para priorizar acciones operativas.

---

## 3) Preguntas analíticas que responde el proyecto

1) **¿Cuál es el tiempo típico de entrega (end-to-end)?**  
2) **¿Qué SLA real (P90/P95) es razonable según el comportamiento actual?**  
3) **¿Qué % de órdenes llega tarde (late_rate)?**  
4) **¿Cuántos días de atraso (delay_days) se observan y cómo se distribuyen?**  
5) **¿Qué estados/categorías presentan mayor riesgo de retraso?**  
6) **¿Hay patrones con payment_type u otros atributos?**

---

## 4) KPIs (definiciones claras + fórmula)

> **Nota:** Todas las métricas se calculan sobre órdenes entregadas cuando aplica (para evitar sesgos).

### 4.1 delivery_time_days (tiempo de entrega)
- **Qué es:** días desde compra hasta entrega al cliente.
- **Fórmula (conceptual):**  
  `delivery_time_days = delivered_customer_date - purchase_timestamp`

### 4.2 delay_days (días de atraso)
- **Qué es:** exceso de días sobre la fecha estimada (solo si llega tarde).
- **Fórmula (conceptual):**  
  `delay_days = max(0, delivered_customer_date - estimated_delivery_date)`

### 4.3 late_rate (% de órdenes tardías)
- **Qué es:** proporción de entregas con atraso > 0.
- **Fórmula (conceptual):**  
  `late_rate = late_orders / delivered_orders`

### 4.4 SLA percentiles (P90/P95)
- **Qué es:** el percentil P90/P95 del tiempo de entrega (en días).  
  Ejemplo: **P90 = 23 días** significa que ~90% de entregas ocurren en **≤ 23 días**.
- **Uso:** definir un SLA realista basado en distribución (evita “promedios” engañosos).

---

## 5) Hallazgos principales (resumen)

A partir de los cálculos realizados durante el proyecto, se obtuvieron indicadores de referencia como:

- **delivery_time_days (entregadas)**: media ~ **12.56** días, mediana ~ **10.22** días  
- **SLA** (percentiles): **P90 ~ 23.10** días | **P95 ~ 29.28** días  
- **late_rate**: ~ **8.11%** de órdenes entregadas llegan tarde  
- En atrasos (delay_days), existe **cola larga** (casos extremos) → se aplicó política de **cap visual** para análisis gráfico sin alterar el dato original.

> Importante: Los números exactos pueden re-generarse ejecutando notebooks/queries. El repo conserva evidencias en exports.

---

## 6) Dashboard (Power BI) — estructura por páginas

El dashboard está diseñado con lógica “executive-first”: primero visión general, luego geografía, luego drivers.

### Página 1 — Resumen SLA (Executive)
- Tarjetas KPI: Delivered Orders, Late Rate, SLA P90/P95 (según medidas)
- Tendencia mensual (entregas / tardanzas)
- Top categorías por late_rate (priorización)

### Página 2 — Geografía (Brasil)
- Mapa coroplético por estado (con jerarquía: **Country > State** para evitar ambigüedad de geocodificación)
- Tabla por estado
- Top estados por late_rate

### Página 3 — Drivers
- Mix de payment_type
- Comparativos por método de pago
- Segmentación adicional (según evidencia exportada)

> Capturas del dashboard se encuentran en la carpeta **Salpicaderos/** (o equivalente).

---

## 7) Arquitectura del proyecto (cómo se construyó)

### 7.1 SQL (PostgreSQL)
Flujo típico:

1) **STG (staging):** tablas/vistas cercanas a la fuente.
2) **CTG (curated):** limpieza y consistencia, llaves, tipado.
3) **DIM (dimensiones):** customer, seller, category, geolocation, date, etc.
4) **MART (hechos):** órdenes + items, métricas listas para BI.
5) **VIEWS:** vistas finales para Power BI y validación cruzada.

**Objetivo:** que Power BI consuma un modelo limpio, evitando cálculos pesados o ambiguos en la capa visual.

### 7.2 Python (pandas) — validación + KPIs
En Python se trabajó con:
- conversión de fechas a datetime (errores → `coerce`)
- control de nulos por estado de orden (entregadas vs no entregadas)
- creación de KPIs: `delivery_time_days`, `delay_days`, percentiles, outliers
- exports a CSV como evidencia (para Power BI y auditoría)

Además, se organizaron utilidades en **src/**:
- módulos de KPIs
- funciones de validación (checks, reconciliación de conteos, negativos, etc.)
- notas / reportes intermedios

### 7.3 Power BI — modelado antes que “decoración”
- Importación de tablas curated/marts desde Postgres
- Corrección de relaciones (evitar “cruzadas” incorrectas)
- Modelo tipo estrella
- Tabla calendario (dim_date) + marcado como tabla de fechas
- Medidas DAX para evitar “sumas infladas” en métricas como late_rate o percentiles
- Visualización final (por páginas)

---

## 8) Uso puntual de IA (Agentes) — cómo se integró sin perder control

Se utilizó un agente LLM como apoyo en:
- estructuración de módulos (`src/`)
- generación de borradores de documentación (README, notas)
- checklist de validaciones y “por qué” de cada paso

**Buenas prácticas aplicadas:**
- No se aceptaron respuestas sin validación en datos.
- Se verificaron resultados con outputs medibles (conteos, percentiles, tasas).
- La IA funcionó como **copiloto**, no como reemplazo del análisis.

---

## 9) Estructura del repositorio (carpetas)

> Los nombres pueden variar según versión. En este repo se usan carpetas como:

- **Salpicaderos/** → Evidencia del dashboard (capturas, exports, pbix si aplica)
- **Cuadernos/** → Notebooks (.ipynb) con el flujo Python
- **Informes/** → Reportes (CSVs, notas, resúmenes)
- **SQL/** → Scripts SQL, vistas, staging/curated/marts
- **src/** → Módulos Python (KPIs + validación)
- **environment.yml** → Entorno reproducible (conda)

---

## 10) Reproducibilidad (cómo correrlo)

### 10.1 Requisitos
- Python (Conda recomendado)
- PostgreSQL
- Power BI Desktop

### 10.2 Crear entorno (Conda)
1) Abrir terminal en el repo
2) Crear entorno desde `environment.yml`:
   - `conda env create -f environment.yml`
3) Activar:
   - `conda activate extraproject` *(o el nombre definido en tu YAML)*

### 10.3 SQL
1) Levantar Postgres (local o servidor)
2) Ejecutar scripts en orden:
   - STG → CTG → DIM → MART → VIEWS

### 10.4 Python
1) Ejecutar notebooks en **Cuadernos/**
2) Verificar:
   - conteos
   - nulos esperados
   - percentiles y tasas
3) Generar exports a **Informes/**

### 10.5 Power BI
1) Abrir el `.pbix` (si está incluido)
2) Configurar credenciales a Postgres
3) Refresh
4) Validar:
   - medidas (late_rate como promedio/tasa, no suma)
   - mapa con jerarquía (Country > State)

---

## 11) Archivos excluidos (tamaño / no necesarios)

Para mantener el repo ligero y profesional:
- No se suben fuentes pesadas innecesarias
- No se suben datasets crudos completos si afectan tamaño/licencia
- No se suben caches/archivos temporales

Esto se controla con un **.gitignore** y con criterio de “evidencia > volumen”.

---

## 12) Mejoras futuras (roadmap)
- Página adicional de “Operational drill-down” (pipeline por etapas: approved → shipped → delivered)
- Alertas SLA (umbral, outliers, estados críticos)
- Publicación de versión del dashboard (release)
- Data dictionary formal y diagrama del modelo

---

## Autor / Contacto
**Uriel Olaf Martínez Remigio**  
- LinkedIn: www.linkedin.com/in/olaf-martinez-b06393304
- Correo: martinezremigiou@gmail.com

---
