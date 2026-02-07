"""
validation.py — Validaciones de Calidad de Datos
=================================================

QUÉ HACE ESTE MÓDULO:
Valida la calidad de los datos temporales en órdenes, específicamente:
- Nulos (timestamps faltantes)
- Negativos (inconsistencias donde fecha_fin < fecha_inicio)
- Reconciliación de nulos entre columnas relacionadas

POR QUÉ EXISTE:
Los datos reales suelen tener errores de registro. Antes de calcular
estadísticas, debemos identificar y documentar estos problemas para:
1. No contaminar reportes ejecutivos con datos erróneos
2. Investigar patrones de errores (¿sistema? ¿proceso? ¿manual?)
3. Decidir cómo tratarlos (excluir, corregir, documentar)

CÓMO SE ENLAZA NOTEBOOK → SRC:
    import sys
    sys.path.insert(0, "..")
    from src.validation import check_nulls, check_negative_values, reconcile_nulls

Si modificas este archivo, recarga en el notebook con:
    import importlib
    import src.validation as val
    importlib.reload(val)
"""

import pandas as pd
from typing import List, Dict, Any


# =============================================================================
# CONSTANTES
# =============================================================================

# Mapeo de columnas KPI a sus timestamps de origen (fecha_fin, fecha_inicio)
# Esto permite mostrar los datos crudos cuando hay un valor negativo
STAGE_TIMESTAMP_MAP = {
    "approval_time_days": ("order_approved_at", "order_purchase_timestamp"),
    "preparation_time_days": ("order_delivered_carrier_date", "order_approved_at"),
    "shipping_time_days": ("order_delivered_customer_date", "order_delivered_carrier_date"),
    "purchase_to_carrier_days": ("order_delivered_carrier_date", "order_purchase_timestamp"),
    "carrier_to_customer_days": ("order_delivered_customer_date", "order_delivered_carrier_date"),
}


# =============================================================================
# FUNCIÓN 1: check_nulls
# =============================================================================

def check_nulls(df: pd.DataFrame, columns: List[str]) -> Dict[str, Any]:
    """
    Cuenta cuántos valores nulos (NaN) hay en cada columna.
    
    QUÉ HACE:
    Recorre las columnas especificadas y cuenta cuántos valores son NaN.
    
    POR QUÉ EXISTE:
    Los NaN pueden indicar datos faltantes que afectan cálculos de KPIs.
    Conocer el conteo ayuda a evaluar la cobertura de datos.
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.validation import check_nulls
        nulls = check_nulls(df_orders, ["order_approved_at", "order_delivered_carrier_date"])
        print(nulls)
        # {'order_approved_at': 160, 'order_delivered_carrier_date': 1783}
    
    QUÉ DEVUELVE:
    dict con {nombre_columna: conteo_nulos}
    - Si la columna no existe, devuelve "COLUMNA NO EXISTE"
    
    ERRORES COMUNES:
    - Pasar nombre de columna mal escrito → devuelve "COLUMNA NO EXISTE"
    - No convertir timestamps antes → los NaN pueden aparecer como NaT
    """
    result = {}
    for col in columns:
        if col in df.columns:
            result[col] = int(df[col].isna().sum())
        else:
            result[col] = "COLUMNA NO EXISTE"
    return result


# =============================================================================
# FUNCIÓN 2: check_negative_values
# =============================================================================

def check_negative_values(df: pd.DataFrame, columns: List[str], max_examples: int = 3) -> Dict[str, Any]:
    """
    Cuenta valores negativos por columna e incluye muestras con timestamps.
    
    QUÉ HACE:
    Para cada columna de tiempo (KPI), cuenta cuántos valores son < 0
    y muestra ejemplos con los timestamps originales para investigar.
    
    POR QUÉ EXISTE:
    Un tiempo negativo (ej: -3 días) significa que fecha_fin < fecha_inicio,
    lo cual es físicamente imposible. Esto indica un error de datos.
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.validation import check_negative_values
        stage_cols = ["approval_time_days", "preparation_time_days", "shipping_time_days"]
        negatives = check_negative_values(df_orders, stage_cols)
        
        for col, data in negatives.items():
            print(f"{col}: {data['count']} negativos")
            for ex in data['examples']:
                print(f"  Fila {ex['index']}: {ex['value_days']} días")
    
    QUÉ DEVUELVE:
    dict con estructura:
        {
            "columna": {
                "count": número_de_negativos,
                "examples": [
                    {"index": 123, "value_days": -2.5, "ts_end": "2017-09-...", "ts_start": "2017-09-..."},
                    ...
                ]
            }
        }
    
    INTERPRETACIÓN NEGOCIO:
    - approval_time < 0: aprobación registrada ANTES de compra (error de sistema)
    - preparation_time < 0: carrier recogió ANTES de aprobación
    - shipping_time < 0: cliente recibió ANTES que carrier (¿corrección manual?)
    
    ERRORES COMUNES:
    - No ejecutar build_stage_kpis() antes → columnas no existen
    """
    result = {}
    for col in columns:
        if col not in df.columns:
            result[col] = {"count": 0, "examples": [], "note": "COLUMNA NO EXISTE"}
            continue
        
        mask = df[col] < 0
        count = int(mask.sum())
        
        # Construir ejemplos con timestamps relacionados
        examples = []
        if count > 0:
            sample_df = df.loc[mask].head(max_examples)
            ts_end_col, ts_start_col = STAGE_TIMESTAMP_MAP.get(col, (None, None))
            
            for idx, row in sample_df.iterrows():
                example = {
                    "index": int(idx),
                    "value_days": round(float(row[col]), 4),
                }
                if ts_end_col and ts_end_col in df.columns:
                    example["ts_end"] = str(row[ts_end_col]) if pd.notna(row[ts_end_col]) else None
                if ts_start_col and ts_start_col in df.columns:
                    example["ts_start"] = str(row[ts_start_col]) if pd.notna(row[ts_start_col]) else None
                examples.append(example)
        
        result[col] = {"count": count, "examples": examples}
    
    return result


# =============================================================================
# FUNCIÓN 3: summarize_negative_root_causes
# =============================================================================

def summarize_negative_root_causes(df: pd.DataFrame, col: str, n: int = 20) -> pd.DataFrame:
    """
    Genera un DataFrame con muestra de negativos y sus timestamps para diagnóstico.
    
    QUÉ HACE:
    Filtra las filas con valores negativos en la columna especificada y
    devuelve un DataFrame con las columnas relevantes para investigar.
    
    POR QUÉ EXISTE:
    Cuando hay muchos negativos (ej: 1359 en preparation_time), necesitas
    ver una muestra legible para identificar patrones de error.
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.validation import summarize_negative_root_causes
        df_neg = summarize_negative_root_causes(df_orders, "preparation_time_days", n=10)
        display(df_neg)  # Ver tabla con timestamps y valor negativo
    
    QUÉ DEVUELVE:
    pd.DataFrame con columnas:
        - order_id (si existe)
        - ts_start: timestamp de inicio
        - ts_end: timestamp de fin
        - value_days: valor negativo (días)
        - delta_explanation: "ts_end < ts_start" o similar
    
    INTERPRETACIÓN NEGOCIO:
    - Si todos los negativos tienen un patrón similar (ej: misma fecha),
      podría indicar un error de importación o sistema
    - Si son aleatorios, podría ser corrección manual incorrecta
    """
    if col not in df.columns:
        return pd.DataFrame({"error": [f"Columna '{col}' no existe"]})
    
    ts_end_col, ts_start_col = STAGE_TIMESTAMP_MAP.get(col, (None, None))
    
    # Filtrar negativos
    mask = df[col] < 0
    df_neg = df.loc[mask].head(n).copy()
    
    if len(df_neg) == 0:
        return pd.DataFrame({"message": ["No hay valores negativos en esta columna"]})
    
    # Construir DataFrame de diagnóstico
    result_cols = []
    
    # ID de la orden si existe
    if "order_id" in df.columns:
        result_cols.append("order_id")
    
    # Timestamps
    if ts_start_col and ts_start_col in df.columns:
        result_cols.append(ts_start_col)
    if ts_end_col and ts_end_col in df.columns:
        result_cols.append(ts_end_col)
    
    # Valor negativo
    result_cols.append(col)
    
    df_result = df_neg[result_cols].copy()
    
    # Agregar explicación
    if ts_end_col and ts_start_col and ts_end_col in df.columns and ts_start_col in df.columns:
        df_result["pattern"] = df_neg.apply(
            lambda row: "ts_end < ts_start" if pd.notna(row[ts_end_col]) and pd.notna(row[ts_start_col]) else "NaT present",
            axis=1
        )
    
    # Renombrar para legibilidad
    rename_map = {
        ts_start_col: "ts_start" if ts_start_col else None,
        ts_end_col: "ts_end" if ts_end_col else None,
        col: "value_days",
    }
    rename_map = {k: v for k, v in rename_map.items() if k is not None}
    df_result = df_result.rename(columns=rename_map)
    
    return df_result


# =============================================================================
# FUNCIÓN 4: reconcile_nulls
# =============================================================================

def reconcile_nulls(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Reconcilia diferencia entre NaN en timestamps individuales vs KPIs combinados.
    
    QUÉ HACE:
    Verifica que el conteo de NaN en carrier_to_customer_days sea igual
    al conteo de órdenes donde falta AL MENOS UNO de los timestamps.
    
    POR QUÉ EXISTE:
    Si calculas: KPI = fecha_B - fecha_A
    Y falta fecha_A O fecha_B → KPI será NaN.
    Esta función valida que la propagación de nulos sea correcta.
    
    CONTEXTO MATEMÁTICO:
    null_ANY = null_A + null_B - null_BOTH
    (Principio de inclusión-exclusión)
    
    EJEMPLO DE USO EN NOTEBOOK:
        from src.validation import reconcile_nulls
        rec = reconcile_nulls(df_orders)
        
        print(f"Reconciliation OK: {rec['reconciliation_ok']}")
        print(f"Reason: {rec['reconciliation_reason']}")
    
    QUÉ DEVUELVE:
    dict con:
        - null_customer_date: int (NaN en order_delivered_customer_date)
        - null_carrier_date: int (NaN en order_delivered_carrier_date)
        - null_ANY: int (órdenes donde falta CUALQUIERA)
        - null_BOTH: int (órdenes donde faltan AMBOS)
        - carrier_to_customer_days_NaN: int
        - reconciliation_ok: bool (True si null_ANY == carrier_NaN)
        - reconciliation_reason: str explicando el resultado
    
    INTERPRETACIÓN NEGOCIO:
    - reconciliation_ok = True: los nulos se propagan correctamente
    - reconciliation_ok = False: hay inconsistencia, revisar cálculo de KPI
    """
    # Máscaras booleanas
    null_customer = df["order_delivered_customer_date"].isna()
    null_carrier = df["order_delivered_carrier_date"].isna()
    
    # Operación OR: True si falta CUALQUIERA
    null_any = null_customer | null_carrier
    # Operación AND: True si faltan AMBOS
    null_both = null_customer & null_carrier
    
    # NaN en el KPI calculado
    kpi_col = "carrier_to_customer_days"
    if kpi_col in df.columns:
        kpi_nan = int(df[kpi_col].isna().sum())
    else:
        kpi_nan = None
    
    # Conteos
    n_customer = int(null_customer.sum())
    n_carrier = int(null_carrier.sum())
    n_any = int(null_any.sum())
    n_both = int(null_both.sum())
    
    # Validación de reconciliación
    if kpi_nan is not None:
        reconciliation_ok = (n_any == kpi_nan)
        if reconciliation_ok:
            reconciliation_reason = f"OK: null_ANY ({n_any}) == carrier_to_customer_days_NaN ({kpi_nan})"
        else:
            reconciliation_reason = f"MISMATCH: null_ANY ({n_any}) != carrier_to_customer_days_NaN ({kpi_nan})"
    else:
        reconciliation_ok = False
        reconciliation_reason = "KPI carrier_to_customer_days no existe en DataFrame"
    
    return {
        "null_customer_date": n_customer,
        "null_carrier_date": n_carrier,
        "null_ANY": n_any,
        "null_BOTH": n_both,
        "carrier_to_customer_days_NaN": kpi_nan if kpi_nan is not None else "KPI NO EXISTE",
        "reconciliation_ok": reconciliation_ok,
        "reconciliation_reason": reconciliation_reason,
    }


