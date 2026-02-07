"""
kpis_journey.py — KPIs por Etapa del Journey de Entrega
=======================================================

QUÉ HACE ESTE MÓDULO:
Calcula y limpia los tiempos de cada etapa del journey de una orden:
  purchase → approved → carrier → customer

POR QUÉ EXISTE:
Los timestamps crudos pueden tener NaN (datos faltantes) o valores negativos
(inconsistencias donde fecha_fin < fecha_inicio). Este módulo:
1. Calcula los KPIs de tiempo por etapa
2. Crea versiones "limpias" donde negativos → NaN
3. Genera resúmenes estadísticos usando solo valores válidos

CÓMO SE ENLAZA NOTEBOOK → SRC:
El notebook importa funciones desde src/ usando:
    import sys
    sys.path.insert(0, "..")  # Permite buscar en carpeta padre
    from src.kpis_journey import build_stage_kpis, clean_stage_kpis, stage_summary_full

Si modificas este archivo, recarga en el notebook con:
    import importlib
    import src.kpis_journey as kj
    importlib.reload(kj)

ETAPAS DEL JOURNEY:
1. approval_time_days: purchase → approved (velocidad de pago)
2. preparation_time_days: approved → carrier (seller prepara)
3. shipping_time_days: carrier → customer (tránsito logístico)
4. purchase_to_carrier_days: purchase → carrier (consolidado pre-envío)
"""

import numpy as np
import pandas as pd
from typing import Tuple


# =============================================================================
# CONSTANTES
# =============================================================================

# Columnas de KPI por etapa (orden lógico del journey)
STAGE_COLS = [
    "approval_time_days",
    "preparation_time_days",
    "shipping_time_days",
    "purchase_to_carrier_days",
]

# Columnas limpias (sufijo _clean)
STAGE_COLS_CLEAN = [f"{col}_clean" for col in STAGE_COLS]

# Segundos por día (para conversión de timedelta)
SECONDS_PER_DAY = 86400


# =============================================================================
# FUNCIÓN 1: build_stage_kpis
# =============================================================================

def build_stage_kpis(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calcula KPIs de tiempo por etapa del journey (columnas originales).
    
    QUÉ HACE:
    Crea columnas numéricas (float) con el tiempo en días entre dos timestamps.
    
    POR QUÉ EXISTE:
    Los timestamps crudos (datetime) no son directamente comparables.
    Necesitamos convertirlos a una métrica numérica (días) para análisis.
    
    COLUMNAS CREADAS:
    - approval_time_days: order_approved_at - order_purchase_timestamp
    - preparation_time_days: order_delivered_carrier_date - order_approved_at
    - shipping_time_days: order_delivered_customer_date - order_delivered_carrier_date
    - purchase_to_carrier_days: order_delivered_carrier_date - order_purchase_timestamp
    - carrier_to_customer_days: order_delivered_customer_date - order_delivered_carrier_date
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.kpis_journey import build_stage_kpis
        df_orders = build_stage_kpis(df_orders)
        print(df_orders[["order_id", "approval_time_days", "shipping_time_days"]].head())
    
    QUÉ DEVUELVE:
    El mismo DataFrame con columnas de KPIs agregadas. Los valores pueden ser:
    - Positivos: flujo normal (fecha_fin > fecha_inicio)
    - Cero: mismo día
    - Negativos: inconsistencia (fecha_fin < fecha_inicio) → investigar
    - NaN: falta alguno de los timestamps de origen
    
    ERRORES COMUNES:
    - "KeyError: 'order_approved_at'" → columna no existe, verifica nombres
    - Valores NaT en timestamps → propagarán NaN en el KPI
    - Usar .days en vez de .total_seconds()/86400 → pierde decimales
    """
    # --- 1) approval_time_days ---
    if "approval_time_days" not in df.columns:
        if "order_approved_at" in df.columns and "order_purchase_timestamp" in df.columns:
            df["approval_time_days"] = (
                df["order_approved_at"] - df["order_purchase_timestamp"]
            ).dt.total_seconds() / SECONDS_PER_DAY
    
    # --- 2) preparation_time_days ---
    if "preparation_time_days" not in df.columns:
        if "order_delivered_carrier_date" in df.columns and "order_approved_at" in df.columns:
            df["preparation_time_days"] = (
                df["order_delivered_carrier_date"] - df["order_approved_at"]
            ).dt.total_seconds() / SECONDS_PER_DAY
    
    # --- 3) shipping_time_days ---
    if "shipping_time_days" not in df.columns:
        if "order_delivered_customer_date" in df.columns and "order_delivered_carrier_date" in df.columns:
            df["shipping_time_days"] = (
                df["order_delivered_customer_date"] - df["order_delivered_carrier_date"]
            ).dt.total_seconds() / SECONDS_PER_DAY
    
    # --- 4) purchase_to_carrier_days ---
    if "purchase_to_carrier_days" not in df.columns:
        if "order_delivered_carrier_date" in df.columns and "order_purchase_timestamp" in df.columns:
            df["purchase_to_carrier_days"] = (
                df["order_delivered_carrier_date"] - df["order_purchase_timestamp"]
            ).dt.total_seconds() / SECONDS_PER_DAY
    
    # --- 5) carrier_to_customer_days ---
    if "carrier_to_customer_days" not in df.columns:
        if "order_delivered_customer_date" in df.columns and "order_delivered_carrier_date" in df.columns:
            df["carrier_to_customer_days"] = (
                df["order_delivered_customer_date"] - df["order_delivered_carrier_date"]
            ).dt.total_seconds() / SECONDS_PER_DAY
    
    return df


# =============================================================================
# FUNCIÓN 2: clean_stage_kpis
# =============================================================================

def clean_stage_kpis(df: pd.DataFrame) -> pd.DataFrame:
    """
    Crea columnas *_clean donde valores negativos se convierten a NaN.
    
    QUÉ HACE:
    Para cada columna de etapa (approval_time_days, etc.), crea una versión
    "limpia" (approval_time_days_clean) donde:
    - Valores negativos → NaN (indica inconsistencia, no usar en estadísticas)
    - Valores >= 0 y NaN originales → se mantienen igual
    
    POR QUÉ EXISTE:
    Los valores negativos (fecha_fin < fecha_inicio) son físicamente imposibles
    y distorsionan las estadísticas. Ejemplo: si tenemos -5 días y +10 días,
    la media sería 2.5 días, pero el valor real debería ser ~10 días.
    
    COLUMNAS CREADAS:
    - approval_time_days_clean
    - preparation_time_days_clean
    - shipping_time_days_clean
    - purchase_to_carrier_days_clean
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.kpis_journey import clean_stage_kpis
        df_orders = clean_stage_kpis(df_orders)
        # Verificar que no hay negativos en columnas limpias
        print((df_orders["shipping_time_days_clean"] < 0).sum())  # Debe ser 0
    
    QUÉ DEVUELVE:
    El mismo DataFrame con columnas *_clean agregadas. Las columnas originales
    NO se modifican (puedes comparar raw vs clean).
    
    INTERPRETACIÓN NEGOCIO:
    - n_negative en columna original = órdenes con data quality issue
    - Usar columnas *_clean para reportes ejecutivos y percentiles
    - Documentar cantidad de negativos excluidos en el reporte
    """
    for col in STAGE_COLS:
        clean_col = f"{col}_clean"
        if col in df.columns and clean_col not in df.columns:
            # Copiar columna y reemplazar negativos por NaN
            # np.where(condición, valor_si_true, valor_si_false)
            df[clean_col] = np.where(
                df[col] < 0,      # Si es negativo...
                np.nan,           # ...poner NaN
                df[col]           # ...sino, mantener valor original
            )
    
    return df


# =============================================================================
# FUNCIÓN 3: add_negative_flags
# =============================================================================

def add_negative_flags(df: pd.DataFrame) -> pd.DataFrame:
    """
    Crea flags booleanos para identificar órdenes con valores negativos.
    
    QUÉ HACE:
    Agrega columnas True/False para marcar órdenes problemáticas:
    - has_negative_approval: True si approval_time_days < 0
    - has_negative_preparation: True si preparation_time_days < 0
    - has_negative_shipping: True si shipping_time_days < 0
    - has_negative_purchase_to_carrier: True si purchase_to_carrier_days < 0
    - has_negative_any: True si CUALQUIER etapa tiene valor negativo
    
    POR QUÉ EXISTE:
    Permite filtrar rápidamente las órdenes con problemas de data quality
    para investigación o para excluirlas de ciertos análisis.
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.kpis_journey import add_negative_flags
        df_orders = add_negative_flags(df_orders)
        
        # Ver cuántas órdenes tienen algún negativo
        print(df_orders["has_negative_any"].sum())
        
        # Filtrar solo órdenes "limpias"
        df_clean = df_orders[~df_orders["has_negative_any"]]
    
    QUÉ DEVUELVE:
    El mismo DataFrame con columnas de flags agregadas (bool).
    
    INTERPRETACIÓN NEGOCIO:
    - has_negative_any = True → orden con inconsistencia temporal
    - Usar para segmentar análisis: "órdenes válidas" vs "órdenes con issues"
    """
    # Mapeo de etapa a nombre de flag
    stage_to_flag = {
        "approval_time_days": "has_negative_approval",
        "preparation_time_days": "has_negative_preparation",
        "shipping_time_days": "has_negative_shipping",
        "purchase_to_carrier_days": "has_negative_purchase_to_carrier",
    }
    
    # Crear flag por etapa
    for col, flag_col in stage_to_flag.items():
        if col in df.columns and flag_col not in df.columns:
            df[flag_col] = df[col] < 0
    
    # Crear flag consolidado (any)
    if "has_negative_any" not in df.columns:
        flag_cols = [f for f in stage_to_flag.values() if f in df.columns]
        if flag_cols:
            # any(axis=1) = True si cualquier columna de la fila es True
            df["has_negative_any"] = df[flag_cols].any(axis=1)
    
    return df


# =============================================================================
# FUNCIÓN 4: stage_summary_full (mejorada)
# =============================================================================

def stage_summary_full(df: pd.DataFrame, use_clean: bool = True) -> pd.DataFrame:
    """
    Genera resumen estadístico completo por etapa del journey.
    
    QUÉ HACE:
    Calcula estadísticas descriptivas (conteos, media, percentiles) para cada
    etapa del journey, usando columnas limpias o crudas según se indique.
    
    POR QUÉ EXISTE:
    Los stakeholders necesitan una tabla resumen para entender rápidamente
    los tiempos típicos de cada etapa y detectar anomalías.
    
    PARÁMETROS:
    - df: DataFrame con columnas de KPIs (y *_clean si use_clean=True)
    - use_clean: Si True, usa columnas *_clean (sin negativos). Default: True.
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.kpis_journey import stage_summary_full
        
        # Resumen "oficial" (sin negativos)
        df_summary_clean = stage_summary_full(df_orders, use_clean=True)
        display(df_summary_clean)
        
        # Resumen crudo (para comparar impacto de negativos)
        df_summary_raw = stage_summary_full(df_orders, use_clean=False)
    
    QUÉ DEVUELVE:
    pd.DataFrame con filas = etapas, columnas = métricas:
    - n_total: total de filas en el DataFrame
    - n_valid: órdenes con valor numérico (no NaN)
    - n_null: órdenes sin dato (NaN)
    - n_negative: valores < 0 (solo si use_clean=False)
    - n_used: valores usados para estadísticas (>= 0)
    - mean_days, p50_days, p90_days, p95_days, p99_days, max_days
    
    INTERPRETACIÓN NEGOCIO:
    - p50 (mediana): "la mitad de las órdenes tarda X días o menos"
    - p90: "90% de las órdenes tarda X días o menos"
    - p99: "caso extremo, solo 1% supera X días"
    - Comparar raw vs clean para ver impacto de limpieza
    """
    # Determinar qué columnas usar
    if use_clean:
        cols_to_use = STAGE_COLS_CLEAN
    else:
        cols_to_use = STAGE_COLS
    
    n_total = len(df)
    
    def _stats(series: pd.Series, raw_series: pd.Series = None) -> dict:
        """Calcula estadísticas para una serie."""
        # Valores válidos para estadísticas (no NaN y >= 0)
        s = series.dropna()
        s_valid = s[s >= 0] if len(s) > 0 else s
        
        # Conteo de negativos (de la serie cruda si está disponible)
        if raw_series is not None:
            raw_valid = raw_series.dropna()
            n_negative = int((raw_valid < 0).sum())
        else:
            n_negative = int((s < 0).sum()) if len(s) > 0 else 0
        
        if len(s_valid) == 0:
            return {
                "n_total": n_total,
                "n_valid": int(len(s)),
                "n_null": int(series.isna().sum()),
                "n_negative_raw": n_negative,
                "n_used": 0,
                "mean_days": None, "p50_days": None, "p90_days": None,
                "p95_days": None, "p99_days": None, "max_days": None,
            }
        
        return {
            "n_total": n_total,
            "n_valid": int(len(s)),
            "n_null": int(series.isna().sum()),
            "n_negative_raw": n_negative,
            "n_used": int(len(s_valid)),
            "mean_days": round(float(s_valid.mean()), 2),
            "p50_days": round(float(np.quantile(s_valid, 0.50)), 2),
            "p90_days": round(float(np.quantile(s_valid, 0.90)), 2),
            "p95_days": round(float(np.quantile(s_valid, 0.95)), 2),
            "p99_days": round(float(np.quantile(s_valid, 0.99)), 2),
            "max_days": round(float(s_valid.max()), 2),
        }
    
    rows = []
    for i, col in enumerate(cols_to_use):
        # Obtener columna base (sin _clean) para conteo de negativos
        base_col = STAGE_COLS[i]
        raw_series = df[base_col] if base_col in df.columns else None
        
        if col in df.columns:
            stats = _stats(df[col], raw_series)
            stats["stage"] = base_col  # Nombre sin _clean para legibilidad
            rows.append(stats)
    
    # Crear DataFrame resultado
    df_result = pd.DataFrame(rows)
    if len(df_result) > 0:
        df_result = df_result.set_index("stage")
        col_order = ["n_total", "n_valid", "n_null", "n_negative_raw", "n_used",
                     "mean_days", "p50_days", "p90_days", "p95_days", "p99_days", "max_days"]
        df_result = df_result[[c for c in col_order if c in df_result.columns]]
    
    return df_result


# =============================================================================
# FUNCIÓN 5: get_both_summaries (conveniencia)
# =============================================================================

def get_both_summaries(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Genera resúmenes raw y clean en una sola llamada para comparación.
    
    QUÉ HACE:
    Llama a stage_summary_full dos veces (use_clean=False y True) y devuelve
    ambos DataFrames para que puedas compararlos lado a lado.
    
    POR QUÉ EXISTE:
    Facilita la comparación del impacto de la limpieza de negativos en las
    estadísticas. Evita tener que llamar la función dos veces manualmente.
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.kpis_journey import get_both_summaries
        df_raw, df_clean = get_both_summaries(df_orders)
        
        print("=== RAW ===")
        display(df_raw)
        print("=== CLEAN ===")
        display(df_clean)
    
    QUÉ DEVUELVE:
    Tupla de (df_summary_raw, df_summary_clean).
    """
    df_raw = stage_summary_full(df, use_clean=False)
    df_clean = stage_summary_full(df, use_clean=True)
    return df_raw, df_clean


# =============================================================================
# FUNCIÓN 6: build_end_to_end_kpi
# =============================================================================

def build_end_to_end_kpi(df: pd.DataFrame) -> pd.DataFrame:
    """
    Crea el KPI total end-to-end (purchase → customer) y su versión limpia.
    
    QUÉ HACE:
    Calcula el tiempo total desde la compra hasta la entrega final al cliente,
    y crea la versión limpia (negativos → NaN) con su flag asociado.
    
    POR QUÉ EXISTE:
    El KPI end-to-end es la métrica principal de experiencia del cliente.
    Es diferente de la suma de etapas porque puede haber gaps entre ellas.
    
    COLUMNAS CREADAS:
    - end_to_end_days: customer_date - purchase_timestamp
    - end_to_end_days_clean: versión sin negativos
    - has_negative_end_to_end: flag booleano
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.kpis_journey import build_end_to_end_kpi
        df_orders = build_end_to_end_kpi(df_orders)
        print(df_orders["end_to_end_days"].describe())
    
    QUÉ DEVUELVE:
    El mismo DataFrame con columnas end-to-end agregadas.
    
    NOTA IMPORTANTE:
    end_to_end_days solo tiene valor para órdenes ENTREGADAS (con customer_date).
    Las órdenes no entregadas tendrán NaN.
    """
    # --- end_to_end_days (raw) ---
    if "end_to_end_days" not in df.columns:
        if "order_delivered_customer_date" in df.columns and "order_purchase_timestamp" in df.columns:
            df["end_to_end_days"] = (
                df["order_delivered_customer_date"] - df["order_purchase_timestamp"]
            ).dt.total_seconds() / SECONDS_PER_DAY
    
    # --- end_to_end_days_clean ---
    if "end_to_end_days_clean" not in df.columns and "end_to_end_days" in df.columns:
        df["end_to_end_days_clean"] = np.where(
            df["end_to_end_days"] < 0,
            np.nan,
            df["end_to_end_days"]
        )
    
    # --- has_negative_end_to_end ---
    if "has_negative_end_to_end" not in df.columns and "end_to_end_days" in df.columns:
        df["has_negative_end_to_end"] = df["end_to_end_days"] < 0
    
    return df


# =============================================================================
# FUNCIÓN 7: end_to_end_summary
# =============================================================================

def end_to_end_summary(df: pd.DataFrame, use_clean: bool = True) -> pd.DataFrame:
    """
    Genera resumen estadístico del KPI end-to-end.
    
    QUÉ HACE:
    Calcula estadísticas descriptivas para end_to_end_days, similar a stage_summary_full.
    
    POR QUÉ EXISTE:
    Proporciona una tabla resumen del KPI principal de experiencia del cliente,
    con el mismo formato que los resúmenes de etapas para consistencia.
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.kpis_journey import end_to_end_summary
        df_e2e = end_to_end_summary(df_orders, use_clean=True)
        display(df_e2e)
    
    QUÉ DEVUELVE:
    pd.DataFrame con una fila (end_to_end) y columnas de métricas.
    """
    col = "end_to_end_days_clean" if use_clean else "end_to_end_days"
    raw_col = "end_to_end_days"
    
    if col not in df.columns:
        return pd.DataFrame({"error": [f"Columna '{col}' no existe. Ejecuta build_end_to_end_kpi() primero."]})
    
    n_total = len(df)
    series = df[col]
    raw_series = df[raw_col] if raw_col in df.columns else series
    
    s = series.dropna()
    s_valid = s[s >= 0] if len(s) > 0 else s
    
    # Conteo de negativos (de la serie cruda)
    raw_valid = raw_series.dropna()
    n_negative_raw = int((raw_valid < 0).sum())
    
    stats = {
        "stage": "end_to_end",
        "n_total": n_total,
        "n_valid": int(len(s)),
        "n_null": int(series.isna().sum()),
        "n_negative_raw": n_negative_raw,
        "n_used": int(len(s_valid)),
        "mean_days": round(float(s_valid.mean()), 2) if len(s_valid) > 0 else None,
        "p50_days": round(float(np.quantile(s_valid, 0.50)), 2) if len(s_valid) > 0 else None,
        "p90_days": round(float(np.quantile(s_valid, 0.90)), 2) if len(s_valid) > 0 else None,
        "p95_days": round(float(np.quantile(s_valid, 0.95)), 2) if len(s_valid) > 0 else None,
        "p99_days": round(float(np.quantile(s_valid, 0.99)), 2) if len(s_valid) > 0 else None,
        "max_days": round(float(s_valid.max()), 2) if len(s_valid) > 0 else None,
    }
    
    df_result = pd.DataFrame([stats]).set_index("stage")
    return df_result


# =============================================================================
# FUNCIÓN 8: reconcile_stages_vs_total
# =============================================================================

def reconcile_stages_vs_total(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compara suma de etapas vs end-to-end para detectar gaps.
    
    QUÉ HACE:
    Calcula la diferencia entre el tiempo end-to-end y la suma de las etapas
    individuales (approval + preparation + shipping).
    
    POR QUÉ EXISTE:
    Si hay un "gap" significativo, puede indicar tiempos no contabilizados
    entre etapas (ej: tiempo en cola, retrasos de sistema, etc.).
    
    FÓRMULA:
    delta_days = end_to_end_days - (approval + preparation + shipping)
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.kpis_journey import reconcile_stages_vs_total
        df_orders = reconcile_stages_vs_total(df_orders)
        print(df_orders["delta_stages_vs_total"].describe())
    
    QUÉ DEVUELVE:
    DataFrame con columna delta_stages_vs_total agregada.
    
    INTERPRETACIÓN:
    - delta ~ 0: las etapas suman correctamente al total
    - delta > 0: hay tiempo no contabilizado entre etapas
    - delta < 0: overlap o error de datos
    """
    # Usar columnas limpias para el cálculo
    approval = "approval_time_days_clean"
    preparation = "preparation_time_days_clean"
    shipping = "shipping_time_days_clean"
    end_to_end = "end_to_end_days_clean"
    
    required_cols = [approval, preparation, shipping, end_to_end]
    missing = [c for c in required_cols if c not in df.columns]
    
    if missing:
        # Crear columna con NaN si faltan columnas necesarias
        df["delta_stages_vs_total"] = np.nan
        return df
    
    # Suma de etapas (approval + preparation + shipping)
    df["sum_stages_clean"] = (
        df[approval].fillna(0) + 
        df[preparation].fillna(0) + 
        df[shipping].fillna(0)
    )
    
    # Delta: end_to_end - suma de etapas
    # Solo donde todas las columnas tienen valores
    mask_all_valid = (
        df[approval].notna() & 
        df[preparation].notna() & 
        df[shipping].notna() & 
        df[end_to_end].notna()
    )
    
    df["delta_stages_vs_total"] = np.where(
        mask_all_valid,
        df[end_to_end] - df["sum_stages_clean"],
        np.nan
    )
    
    return df


def delta_summary(df: pd.DataFrame) -> pd.DataFrame:
    """
    Genera resumen estadístico del delta (gap) entre etapas y total.
    
    QUÉ HACE:
    Calcula estadísticas descriptivas para delta_stages_vs_total.
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.kpis_journey import delta_summary
        df_delta = delta_summary(df_orders)
        display(df_delta)
    
    INTERPRETACIÓN:
    - mean/p50 cercano a 0: las etapas explican bien el total
    - mean/p50 > 1 día: hay gaps significativos entre etapas
    """
    col = "delta_stages_vs_total"
    
    if col not in df.columns:
        return pd.DataFrame({"error": ["Columna delta_stages_vs_total no existe. Ejecuta reconcile_stages_vs_total() primero."]})
    
    s = df[col].dropna()
    
    if len(s) == 0:
        return pd.DataFrame({"error": ["No hay valores válidos para calcular delta."]})
    
    stats = {
        "metric": "delta_stages_vs_total",
        "n_valid": int(len(s)),
        "mean_days": round(float(s.mean()), 4),
        "p50_days": round(float(np.quantile(s, 0.50)), 4),
        "p90_days": round(float(np.quantile(s, 0.90)), 4),
        "p95_days": round(float(np.quantile(s, 0.95)), 4),
        "max_days": round(float(s.max()), 4),
        "min_days": round(float(s.min()), 4),
    }
    
    return pd.DataFrame([stats]).set_index("metric")


# =============================================================================
# FUNCIÓN 9: negative_flags_counts
# =============================================================================

def negative_flags_counts(df: pd.DataFrame) -> pd.DataFrame:
    """
    Cuenta las ocurrencias de cada flag de negativos.
    
    QUÉ HACE:
    Genera una tabla con el conteo de órdenes marcadas con cada flag de negativo.
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.kpis_journey import negative_flags_counts
        df_flags = negative_flags_counts(df_orders)
        display(df_flags)
    """
    flag_cols = [
        "has_negative_approval",
        "has_negative_preparation",
        "has_negative_shipping",
        "has_negative_purchase_to_carrier",
        "has_negative_end_to_end",
        "has_negative_any",
    ]
    
    counts = []
    for col in flag_cols:
        if col in df.columns:
            count = int(df[col].sum())
            pct = round(100 * count / len(df), 2)
            counts.append({"flag": col, "count": count, "pct_of_total": pct})
    
    return pd.DataFrame(counts).set_index("flag")


# =============================================================================
# FUNCIÓN 10: export_all_summaries
# =============================================================================

def export_all_summaries(df: pd.DataFrame, output_dir: str = "reports") -> dict:
    """
    Exporta todos los resúmenes a archivos CSV en el directorio especificado.
    
    QUÉ HACE:
    Genera y guarda los siguientes archivos:
    - stage_summary_raw.csv
    - stage_summary_clean.csv
    - end_to_end_summary_raw.csv
    - end_to_end_summary_clean.csv
    - negative_flags_counts.csv
    - delta_summary.csv
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.kpis_journey import export_all_summaries
        result = export_all_summaries(df_orders, output_dir="../reports")
        print(result)  # Muestra rutas de archivos creados
    
    QUÉ DEVUELVE:
    dict con {nombre_archivo: ruta_completa} de los archivos creados.
    
    NOTA:
    El directorio debe existir. Si no existe, la función fallará.
    """
    import os
    
    exports = {}
    
    # Stage summaries
    df_raw = stage_summary_full(df, use_clean=False)
    df_clean = stage_summary_full(df, use_clean=True)
    
    path_raw = os.path.join(output_dir, "stage_summary_raw.csv")
    path_clean = os.path.join(output_dir, "stage_summary_clean.csv")
    df_raw.to_csv(path_raw)
    df_clean.to_csv(path_clean)
    exports["stage_summary_raw"] = path_raw
    exports["stage_summary_clean"] = path_clean
    
    # End-to-end summaries
    df_e2e_raw = end_to_end_summary(df, use_clean=False)
    df_e2e_clean = end_to_end_summary(df, use_clean=True)
    
    path_e2e_raw = os.path.join(output_dir, "end_to_end_summary_raw.csv")
    path_e2e_clean = os.path.join(output_dir, "end_to_end_summary_clean.csv")
    df_e2e_raw.to_csv(path_e2e_raw)
    df_e2e_clean.to_csv(path_e2e_clean)
    exports["end_to_end_summary_raw"] = path_e2e_raw
    exports["end_to_end_summary_clean"] = path_e2e_clean
    
    # Negative flags counts
    df_flags = negative_flags_counts(df)
    path_flags = os.path.join(output_dir, "negative_flags_counts.csv")
    df_flags.to_csv(path_flags)
    exports["negative_flags_counts"] = path_flags
    
    # Delta summary
    df_delta = delta_summary(df)
    path_delta = os.path.join(output_dir, "delta_summary.csv")
    df_delta.to_csv(path_delta)
    exports["delta_summary"] = path_delta
    
    return exports
