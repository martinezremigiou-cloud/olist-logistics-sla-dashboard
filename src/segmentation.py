"""
segmentation.py — Análisis de Drivers y Segmentación
=====================================================

QUÉ HACE ESTE MÓDULO:
Construye datasets enriquecidos con joins y genera análisis segmentado
del KPI end-to-end por diferentes dimensiones (estado, pago, categoría).

POR QUÉ EXISTE:
Para identificar qué factores (drivers) afectan más los tiempos de entrega:
- ¿Hay estados con entregas más lentas?
- ¿El método de pago impacta el tiempo?
- ¿Algunas categorías de producto tardan más?

CÓMO SE ENLAZA NOTEBOOK → SRC:
    import sys
    sys.path.insert(0, "..")
    from src.segmentation import build_enriched_orders, segment_summary

Si modificas este archivo, recarga en el notebook con:
    import importlib
    import src.segmentation as seg
    importlib.reload(seg)
"""

import numpy as np
import pandas as pd
from typing import List, Tuple, Optional
import os


# =============================================================================
# FUNCIÓN 1: build_enriched_orders
# =============================================================================

def build_enriched_orders(
    df_orders: pd.DataFrame,
    df_customers: pd.DataFrame,
    df_payments: pd.DataFrame,
    df_order_items: pd.DataFrame,
    df_products: pd.DataFrame,
) -> pd.DataFrame:
    """
    Construye dataset enriquecido con joins mínimos para segmentación.
    
    QUÉ HACE:
    Une df_orders con información de customers, payments, items y products
    para tener las dimensiones necesarias para segmentar.
    
    POR QUÉ EXISTE:
    Los KPIs de tiempo están en df_orders, pero las dimensiones de
    segmentación (estado, pago, categoría) están en otras tablas.
    
    JOINS REALIZADOS:
    1. orders + customers → customer_state
    2. orders + payments → payment_type (agregado: tipo dominante)
    3. orders + order_items + products → product_category_name (primera categoría)
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.segmentation import build_enriched_orders
        df_enriched = build_enriched_orders(
            df_orders, df_customers, df_payments, df_order_items, df_products
        )
        print(df_enriched[["order_id", "customer_state", "payment_type", "product_category"]].head())
    
    QUÉ DEVUELVE:
    pd.DataFrame con columnas originales de df_orders + columnas adicionales:
    - customer_state: str (ej: "SP", "RJ", "MG")
    - payment_type: str (tipo de pago dominante de la orden)
    - product_category: str (categoría del primer producto de la orden)
    
    NOTA SOBRE DUPLICADOS:
    Una orden puede tener múltiples pagos y múltiples items.
    Tomamos el PRIMERO de cada uno para evitar duplicar filas.
    """
    # Copia para no modificar el original
    df = df_orders.copy()
    n_original = len(df)
    
    # --- JOIN 1: customers (customer_state) ---
    if "customer_id" in df.columns and "customer_state" in df_customers.columns:
        df = df.merge(
            df_customers[["customer_id", "customer_state"]],
            on="customer_id",
            how="left"
        )
    
    # --- JOIN 2: payments (payment_type dominante) ---
    # Una orden puede tener múltiples pagos; tomamos el de mayor valor
    if "order_id" in df_payments.columns and "payment_type" in df_payments.columns:
        # Agregar: tomar el payment_type con mayor payment_value por orden
        if "payment_value" in df_payments.columns:
            df_pay_agg = (
                df_payments
                .sort_values("payment_value", ascending=False)
                .drop_duplicates(subset=["order_id"], keep="first")
                [["order_id", "payment_type"]]
            )
        else:
            # Si no hay payment_value, tomar el primero
            df_pay_agg = (
                df_payments
                .drop_duplicates(subset=["order_id"], keep="first")
                [["order_id", "payment_type"]]
            )
        df = df.merge(df_pay_agg, on="order_id", how="left")
    
    # --- JOIN 3: order_items + products (product_category) ---
    # Una orden puede tener múltiples items; tomamos el primero
    if "order_id" in df_order_items.columns and "product_id" in df_order_items.columns:
        # Primero: items agregados (primer item por orden)
        df_items_first = (
            df_order_items
            .drop_duplicates(subset=["order_id"], keep="first")
            [["order_id", "product_id"]]
        )
        
        # Segundo: join con products para obtener categoría
        if "product_id" in df_products.columns and "product_category_name" in df_products.columns:
            df_items_first = df_items_first.merge(
                df_products[["product_id", "product_category_name"]],
                on="product_id",
                how="left"
            )
            df_items_first = df_items_first[["order_id", "product_category_name"]]
            df_items_first = df_items_first.rename(columns={"product_category_name": "product_category"})
            
            df = df.merge(df_items_first, on="order_id", how="left")
    
    # Validar que no se duplicaron filas
    n_final = len(df)
    if n_final != n_original:
        print(f"⚠️ ADVERTENCIA: Filas cambiaron de {n_original} a {n_final} después de joins")
    
    return df


# =============================================================================
# FUNCIÓN 2: segment_summary
# =============================================================================

def segment_summary(
    df: pd.DataFrame,
    segment_col: str,
    kpi_col: str = "end_to_end_days_clean",
    min_orders: int = 30,
) -> pd.DataFrame:
    """
    Genera resumen estadístico del KPI agrupado por dimensión de segmentación.
    
    QUÉ HACE:
    Agrupa el DataFrame por una columna de segmentación y calcula
    estadísticas del KPI para cada grupo.
    
    POR QUÉ EXISTE:
    Permite comparar rendimiento entre segmentos (ej: estado A vs estado B)
    y detectar cuáles tienen tiempos anómalos.
    
    PARÁMETROS:
    - df: DataFrame con columnas de KPI y segmentación
    - segment_col: nombre de la columna de segmentación (ej: "customer_state")
    - kpi_col: columna del KPI a analizar (default: "end_to_end_days_clean")
    - min_orders: mínimo de órdenes para incluir el segmento (evita ruido)
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.segmentation import segment_summary
        df_by_state = segment_summary(df_enriched, "customer_state")
        display(df_by_state.head(10))  # Top 10 peores estados
    
    QUÉ DEVUELVE:
    pd.DataFrame ordenado por p50 (mediana) descendente, con columnas:
    - segment: valor del segmento
    - n_orders: conteo de órdenes
    - n_valid: órdenes con KPI válido
    - mean_days, p50_days, p90_days, p95_days, max_days
    - rank_worst: ranking (1 = peor mediana)
    
    INTERPRETACIÓN:
    - rank_worst = 1 → segmento con mayor mediana (más lento)
    - rank_worst alto → segmento con menor mediana (más rápido)
    """
    if segment_col not in df.columns:
        return pd.DataFrame({"error": [f"Columna '{segment_col}' no existe"]})
    
    if kpi_col not in df.columns:
        return pd.DataFrame({"error": [f"Columna '{kpi_col}' no existe"]})
    
    def _agg(group):
        s = group[kpi_col].dropna()
        s_valid = s[s >= 0] if len(s) > 0 else s
        
        if len(s_valid) < min_orders:
            return None  # Excluir segmentos con pocas órdenes
        
        return pd.Series({
            "n_orders": len(group),
            "n_valid": len(s_valid),
            "mean_days": round(float(s_valid.mean()), 2),
            "p50_days": round(float(np.quantile(s_valid, 0.50)), 2),
            "p90_days": round(float(np.quantile(s_valid, 0.90)), 2),
            "p95_days": round(float(np.quantile(s_valid, 0.95)), 2),
            "max_days": round(float(s_valid.max()), 2),
        })
    
    # Agrupar y aplicar
    result = df.groupby(segment_col).apply(_agg, include_groups=False).dropna()
    
    if len(result) == 0:
        return pd.DataFrame({"error": ["No hay segmentos con suficientes órdenes"]})
    
    result = result.reset_index().rename(columns={segment_col: "segment"})
    
    # Ordenar por p50 descendente (peores primero) y agregar ranking
    result = result.sort_values("p50_days", ascending=False).reset_index(drop=True)
    result["rank_worst"] = range(1, len(result) + 1)
    
    return result


# =============================================================================
# FUNCIÓN 3: get_top_segments
# =============================================================================

def get_top_segments(
    df_summary: pd.DataFrame,
    n_worst: int = 10,
    n_best: int = 10,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Extrae los top N peores y mejores segmentos de un resumen.
    
    QUÉ HACE:
    Divide el resumen de segmentación en los extremos: los más lentos
    y los más rápidos según la mediana (p50).
    
    EJEMPLO DE USO EN NOTEBOOK:
        df_worst, df_best = get_top_segments(df_by_state, n_worst=10, n_best=10)
        print("=== PEORES ===")
        display(df_worst)
        print("=== MEJORES ===")
        display(df_best)
    
    QUÉ DEVUELVE:
    Tupla de (df_worst, df_best).
    """
    # Ya está ordenado por p50 descendente (peores primero)
    df_worst = df_summary.head(n_worst).copy()
    df_best = df_summary.tail(n_best).copy()
    
    # Agregar ranking de mejores (invertido)
    df_best["rank_best"] = range(n_best, 0, -1)
    
    return df_worst, df_best


# =============================================================================
# FUNCIÓN 4: run_all_segmentations
# =============================================================================

def run_all_segmentations(
    df: pd.DataFrame,
    kpi_col: str = "end_to_end_days_clean",
    min_orders: int = 30,
) -> dict:
    """
    Ejecuta todas las segmentaciones predefinidas y devuelve los resultados.
    
    QUÉ HACE:
    Calcula segment_summary para customer_state, payment_type, y product_category.
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.segmentation import run_all_segmentations
        results = run_all_segmentations(df_enriched)
        display(results["by_state"])
    
    QUÉ DEVUELVE:
    dict con:
    - "by_state": DataFrame resumen por customer_state
    - "by_payment": DataFrame resumen por payment_type
    - "by_category": DataFrame resumen por product_category
    """
    results = {}
    
    segment_cols = {
        "by_state": "customer_state",
        "by_payment": "payment_type",
        "by_category": "product_category",
    }
    
    for key, col in segment_cols.items():
        if col in df.columns:
            results[key] = segment_summary(df, col, kpi_col, min_orders)
        else:
            results[key] = pd.DataFrame({"error": [f"Columna '{col}' no existe en DataFrame"]})
    
    return results


# =============================================================================
# FUNCIÓN 5: export_segmentation_summaries
# =============================================================================

def export_segmentation_summaries(
    results: dict,
    output_dir: str = "reports",
) -> dict:
    """
    Exporta todos los resúmenes de segmentación a archivos CSV.
    
    QUÉ HACE:
    Guarda cada DataFrame de segmentación en un archivo CSV separado.
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.segmentation import export_segmentation_summaries
        exports = export_segmentation_summaries(results, output_dir="../reports")
        print(exports)
    
    QUÉ DEVUELVE:
    dict con {nombre: ruta_archivo}.
    """
    exports = {}
    
    file_mapping = {
        "by_state": "end_to_end_by_state.csv",
        "by_payment": "end_to_end_by_payment_type.csv",
        "by_category": "end_to_end_by_category.csv",
    }
    
    for key, filename in file_mapping.items():
        if key in results and isinstance(results[key], pd.DataFrame):
            path = os.path.join(output_dir, filename)
            results[key].to_csv(path, index=False)
            exports[key] = path
    
    return exports


# =============================================================================
# FUNCIÓN 6: validate_joins (diagnóstico)
# =============================================================================

def validate_joins(
    df_original: pd.DataFrame,
    df_enriched: pd.DataFrame,
) -> dict:
    """
    Valida que los joins no introdujeron duplicados ni pérdida de filas.
    
    QUÉ HACE:
    Compara el DataFrame original con el enriquecido para detectar problemas.
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.segmentation import validate_joins
        validation = validate_joins(df_orders, df_enriched)
        print(validation)
    
    QUÉ DEVUELVE:
    dict con:
    - n_original: filas originales
    - n_enriched: filas después de joins
    - n_duplicates: órdenes duplicadas (debería ser 0)
    - validation_ok: bool
    """
    n_original = len(df_original)
    n_enriched = len(df_enriched)
    
    # Verificar duplicados por order_id
    if "order_id" in df_enriched.columns:
        n_duplicates = df_enriched["order_id"].duplicated().sum()
    else:
        n_duplicates = None
    
    validation_ok = (n_original == n_enriched) and (n_duplicates == 0 if n_duplicates is not None else True)
    
    return {
        "n_original": n_original,
        "n_enriched": n_enriched,
        "rows_match": n_original == n_enriched,
        "n_duplicate_order_ids": n_duplicates,
        "validation_ok": validation_ok,
    }
