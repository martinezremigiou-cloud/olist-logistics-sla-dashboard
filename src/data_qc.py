"""
data_qc.py — Quality Check de Tablas Base (Corregido)
======================================================

QUÉ HACE ESTE MÓDULO:
Audita las tablas fuente para detectar problemas de calidad ANTES de usarlas
en joins y segmentaciones. Incluye verificación de integridad referencial (FK).

POR QUÉ EXISTE:
Los joins pueden fallar o dar resultados incorrectos si:
- Hay duplicados en llaves primarias
- Faltan valores en columnas críticas para join
- Las llaves foráneas no tienen correspondencia en la tabla padre

Este módulo NO modifica datos, solo MIDE y REPORTA.

LLAVES CORRECTAS POR TABLA (importante para evitar falsos duplicados):
- orders: order_id (1 fila por orden)
- customers: customer_id (1 fila por cliente)
- products: product_id (1 fila por producto)
- payments: (order_id, payment_sequential) → 1 orden puede tener N pagos
- order_items: (order_id, order_item_id) → 1 orden puede tener N items

CÓMO SE ENLAZA NOTEBOOK → SRC:
    import sys
    sys.path.insert(0, "..")
    from src.data_qc import run_qc_sources, run_fk_qc, export_all_qc
"""

import numpy as np
import pandas as pd
from typing import List, Dict, Any, Tuple
import os


# =============================================================================
# CONFIGURACIÓN DE TABLAS (LLAVES CORRECTAS)
# =============================================================================

TABLE_CONFIG = {
    "orders": {
        "key_cols": ["order_id"],
        "critical_cols": ["order_id", "customer_id"],
        "segment_cols": [],
    },
    "customers": {
        "key_cols": ["customer_id"],
        "critical_cols": ["customer_id", "customer_state"],
        "segment_cols": ["customer_state"],
    },
    "payments": {
        # LLAVE COMPUESTA: evita marcar pagos múltiples como "duplicados"
        "key_cols": ["order_id", "payment_sequential"],
        "critical_cols": ["order_id", "payment_type"],
        "segment_cols": ["payment_type"],
        "is_one_to_many": True,
        "parent_key": "order_id",
    },
    "order_items": {
        # LLAVE COMPUESTA: 1 orden puede tener múltiples items
        "key_cols": ["order_id", "order_item_id"],
        "critical_cols": ["order_id", "product_id"],
        "segment_cols": [],
        "is_one_to_many": True,
        "parent_key": "order_id",
    },
    "products": {
        "key_cols": ["product_id"],
        "critical_cols": ["product_id", "product_category_name"],
        "segment_cols": ["product_category_name"],
    },
}

# Relaciones FK para validar integridad referencial
FK_RELATIONS = [
    {
        "name": "orders.customer_id → customers",
        "child_table": "orders",
        "child_col": "customer_id",
        "parent_table": "customers",
        "parent_col": "customer_id",
    },
    {
        "name": "payments.order_id → orders",
        "child_table": "payments",
        "child_col": "order_id",
        "parent_table": "orders",
        "parent_col": "order_id",
    },
    {
        "name": "order_items.order_id → orders",
        "child_table": "order_items",
        "child_col": "order_id",
        "parent_table": "orders",
        "parent_col": "order_id",
    },
    {
        "name": "order_items.product_id → products",
        "child_table": "order_items",
        "child_col": "product_id",
        "parent_table": "products",
        "parent_col": "product_id",
    },
]


# =============================================================================
# FUNCIÓN 1: check_table_basic
# =============================================================================

def check_table_basic(df: pd.DataFrame, table_name: str) -> Dict[str, Any]:
    """
    Reporta métricas básicas de una tabla.
    
    QUÉ HACE:
    Devuelve filas, columnas, memoria, y si las columnas esperadas existen.
    """
    return {
        "table": table_name,
        "n_rows": len(df),
        "n_cols": len(df.columns),
        "memory_mb": round(df.memory_usage(deep=True).sum() / 1024 / 1024, 2),
    }


# =============================================================================
# FUNCIÓN 2: check_key_duplicates
# =============================================================================

def check_key_duplicates(
    df: pd.DataFrame, 
    key_cols: List[str], 
    table_name: str
) -> Dict[str, Any]:
    """
    Detecta duplicados usando la LLAVE CORRECTA (puede ser compuesta).
    
    QUÉ HACE:
    Cuenta filas duplicadas en las columnas de llave primaria.
    
    POR QUÉ ES IMPORTANTE:
    - Si key_cols = ["customer_id"], un duplicado significa 2 clientes con mismo ID (error)
    - Si key_cols = ["order_id", "payment_sequential"], un duplicado significa
      2 pagos con mismo order_id Y mismo sequential (error real)
    - Si solo usáramos ["order_id"] para payments, veríamos "duplicados" que
      en realidad son pagos múltiples válidos (falso positivo)
    
    EJEMPLO:
        # Correcto: llave compuesta para payments
        dup_info = check_key_duplicates(df_payments, ["order_id", "payment_sequential"], "payments")
    """
    result = {
        "table": table_name,
        "key_cols": ",".join(key_cols),
    }
    
    # Verificar que columnas existen
    missing = [c for c in key_cols if c not in df.columns]
    if missing:
        result["error"] = f"columnas_no_existen: {missing}"
        result["n_key_duplicates"] = None
        return result
    
    # Contar duplicados
    n_total = len(df)
    n_unique = df[key_cols].drop_duplicates().shape[0]
    n_duplicates = n_total - n_unique
    
    result["n_total"] = n_total
    result["n_unique_keys"] = n_unique
    result["n_key_duplicates"] = n_duplicates
    result["has_duplicates"] = n_duplicates > 0
    
    return result


# =============================================================================
# FUNCIÓN 3: check_nulls_in_cols
# =============================================================================

def check_nulls_in_cols(
    df: pd.DataFrame, 
    cols: List[str], 
    table_name: str
) -> Dict[str, Any]:
    """
    Cuenta nulos en columnas específicas.
    
    QUÉ HACE:
    Para cada columna, reporta cuántos valores son NaN/None.
    Si la columna no existe, reporta "columna_no_existe" en vez de fallar.
    """
    result = {"table": table_name}
    
    for col in cols:
        if col in df.columns:
            n_null = int(df[col].isna().sum())
            pct_null = round(100 * n_null / len(df), 2) if len(df) > 0 else 0
            result[f"null_{col}"] = n_null
            result[f"pct_null_{col}"] = pct_null
        else:
            result[f"null_{col}"] = "columna_no_existe"
    
    return result


# =============================================================================
# FUNCIÓN 4: check_cardinality
# =============================================================================

def check_cardinality(
    df: pd.DataFrame, 
    group_col: str, 
    table_name: str
) -> Dict[str, Any]:
    """
    Analiza cardinalidad para relaciones 1:N.
    
    QUÉ HACE:
    Cuenta cuántas filas hay por cada valor de group_col.
    Útil para entender cuántos pagos/items tiene cada orden.
    
    POR QUÉ ES IMPORTANTE:
    - payments puede tener múltiples filas por order_id (pagos en cuotas)
    - order_items puede tener múltiples filas por order_id (varios productos)
    - Esto NO es un error, es comportamiento esperado del negocio
    """
    if group_col not in df.columns:
        return {"table": table_name, "error": f"columna_no_existe: {group_col}"}
    
    counts = df.groupby(group_col).size()
    
    return {
        "table": table_name,
        "group_col": group_col,
        "n_groups": len(counts),
        "min_per_group": int(counts.min()),
        "max_per_group": int(counts.max()),
        "mean_per_group": round(float(counts.mean()), 2),
    }


# =============================================================================
# FUNCIÓN 5: check_unique_values
# =============================================================================

def check_unique_values(
    df: pd.DataFrame, 
    col: str, 
    table_name: str,
    top_n: int = 15
) -> pd.DataFrame:
    """
    Lista los valores más frecuentes en una columna de segmentación.
    
    QUÉ HACE:
    Devuelve un DataFrame con value, count, pct para los top N valores.
    Incluye NaN como valor si existe.
    """
    if col not in df.columns:
        return pd.DataFrame({
            "table": [table_name],
            "column": [col],
            "value": ["columna_no_existe"],
            "count": [0],
            "pct": [0],
        })
    
    # Contar incluyendo NaN
    counts = df[col].value_counts(dropna=False).head(top_n)
    
    result = pd.DataFrame({
        "table": table_name,
        "column": col,
        "value": counts.index.astype(str),
        "count": counts.values,
        "pct": (100 * counts.values / len(df)).round(2),
    })
    
    return result


# =============================================================================
# FUNCIÓN 6: check_fk_integrity
# =============================================================================

def check_fk_integrity(
    df_child: pd.DataFrame,
    df_parent: pd.DataFrame,
    child_col: str,
    parent_col: str,
    relation_name: str,
    sample_missing: int = 5,
) -> Dict[str, Any]:
    """
    Verifica integridad referencial (FK coverage).
    
    QUÉ HACE:
    Compara valores de child_col en df_child contra parent_col en df_parent.
    Reporta cuántas llaves foráneas no tienen correspondencia (huérfanos).
    
    POR QUÉ ES IMPORTANTE:
    - Si orders tiene customer_id que no existe en customers, el join perderá filas
    - Un missing_fk_pct alto indica problema de datos
    
    EJEMPLO:
        fk_info = check_fk_integrity(df_orders, df_customers, "customer_id", "customer_id", "orders→customers")
    """
    result = {"relation": relation_name}
    
    # Verificar columnas existen
    if child_col not in df_child.columns:
        result["error"] = f"child_col '{child_col}' no existe"
        return result
    if parent_col not in df_parent.columns:
        result["error"] = f"parent_col '{parent_col}' no existe"
        return result
    
    # Valores únicos en child y parent
    child_values = set(df_child[child_col].dropna().unique())
    parent_values = set(df_parent[parent_col].dropna().unique())
    
    # Calcular huérfanos (en child pero no en parent)
    missing_fks = child_values - parent_values
    
    n_child = len(child_values)
    n_parent = len(parent_values)
    n_missing = len(missing_fks)
    pct_missing = round(100 * n_missing / n_child, 4) if n_child > 0 else 0
    
    result["child_unique_values"] = n_child
    result["parent_unique_values"] = n_parent
    result["missing_fk_count"] = n_missing
    result["missing_fk_pct"] = pct_missing
    result["is_ok"] = n_missing == 0
    
    # Muestra de valores faltantes
    if n_missing > 0:
        sample = list(missing_fks)[:sample_missing]
        result["missing_sample"] = sample
    
    return result


# =============================================================================
# FUNCIÓN 7: run_qc_sources
# =============================================================================

def run_qc_sources(tables: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    """
    Ejecuta QC completo para todas las tablas base.
    
    QUÉ HACE:
    Para cada tabla, calcula: filas, columnas, duplicados en llave correcta, nulos críticos.
    
    PARÁMETROS:
    tables: dict con {"orders": df_orders, "customers": df_customers, ...}
    
    DEVUELVE:
    DataFrame con 1 fila por tabla y métricas de calidad.
    """
    rows = []
    
    for table_name, config in TABLE_CONFIG.items():
        if table_name not in tables:
            continue
        
        df = tables[table_name]
        
        # Básico
        basic = check_table_basic(df, table_name)
        
        # Duplicados con llave correcta
        dup = check_key_duplicates(df, config["key_cols"], table_name)
        
        # Nulos en columnas críticas
        nulls = check_nulls_in_cols(df, config["critical_cols"], table_name)
        
        # Combinar
        row = {
            "table": table_name,
            "n_rows": basic["n_rows"],
            "n_cols": basic["n_cols"],
            "memory_mb": basic["memory_mb"],
            "key_cols": dup.get("key_cols", ""),
            "n_key_duplicates": dup.get("n_key_duplicates", "error"),
            "has_duplicates": dup.get("has_duplicates", None),
        }
        
        # Agregar nulos
        for k, v in nulls.items():
            if k.startswith("null_") or k.startswith("pct_null_"):
                row[k] = v
        
        rows.append(row)
    
    return pd.DataFrame(rows)


# =============================================================================
# FUNCIÓN 8: run_fk_qc
# =============================================================================

def run_fk_qc(tables: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    """
    Verifica integridad referencial para todas las relaciones FK definidas.
    
    PARÁMETROS:
    tables: dict con {"orders": df_orders, "customers": df_customers, ...}
    
    DEVUELVE:
    DataFrame con 1 fila por relación FK y métricas de coverage.
    """
    rows = []
    
    for rel in FK_RELATIONS:
        child_name = rel["child_table"]
        parent_name = rel["parent_table"]
        
        if child_name not in tables or parent_name not in tables:
            continue
        
        fk_result = check_fk_integrity(
            df_child=tables[child_name],
            df_parent=tables[parent_name],
            child_col=rel["child_col"],
            parent_col=rel["parent_col"],
            relation_name=rel["name"],
        )
        
        rows.append({
            "relation": fk_result.get("relation", ""),
            "child_unique_values": fk_result.get("child_unique_values", 0),
            "parent_unique_values": fk_result.get("parent_unique_values", 0),
            "missing_fk_count": fk_result.get("missing_fk_count", 0),
            "missing_fk_pct": fk_result.get("missing_fk_pct", 0),
            "is_ok": fk_result.get("is_ok", False),
            "missing_sample": str(fk_result.get("missing_sample", [])),
        })
    
    return pd.DataFrame(rows)


# =============================================================================
# FUNCIÓN 9: run_unique_values
# =============================================================================

def run_unique_values(tables: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    """
    Genera top valores para columnas de segmentación.
    
    DEVUELVE:
    DataFrame con top valores de customer_state, payment_type, product_category_name.
    """
    dfs = []
    
    for table_name, config in TABLE_CONFIG.items():
        if table_name not in tables:
            continue
        
        df = tables[table_name]
        
        for seg_col in config.get("segment_cols", []):
            df_unique = check_unique_values(df, seg_col, table_name)
            dfs.append(df_unique)
    
    if dfs:
        return pd.concat(dfs, ignore_index=True)
    return pd.DataFrame()


# =============================================================================
# FUNCIÓN 10: run_cardinality_qc
# =============================================================================

def run_cardinality_qc(tables: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    """
    Genera resumen de cardinalidad para tablas 1:N.
    
    DEVUELVE:
    DataFrame con min/mean/max de pagos por orden e items por orden.
    """
    rows = []
    
    cardinality_checks = [
        ("payments", "order_id", "pagos_por_orden"),
        ("order_items", "order_id", "items_por_orden"),
    ]
    
    for table_name, group_col, metric_name in cardinality_checks:
        if table_name not in tables:
            continue
        
        card = check_cardinality(tables[table_name], group_col, table_name)
        
        if "error" not in card:
            rows.append({
                "metric": metric_name,
                "n_groups": card.get("n_groups", 0),
                "min": card.get("min_per_group", 0),
                "mean": card.get("mean_per_group", 0),
                "max": card.get("max_per_group", 0),
            })
    
    return pd.DataFrame(rows)


# =============================================================================
# FUNCIÓN 11: export_all_qc
# =============================================================================

def export_all_qc(
    df_sources: pd.DataFrame,
    df_fk: pd.DataFrame,
    df_unique: pd.DataFrame,
    df_cardinality: pd.DataFrame,
    output_dir: str = "reports"
) -> Dict[str, str]:
    """
    Exporta todos los reportes de QC a archivos CSV.
    
    ARCHIVOS GENERADOS:
    - qc_sources_summary.csv: métricas por tabla
    - qc_fk_summary.csv: integridad referencial
    - qc_unique_values.csv: top valores de segmentación
    - qc_cardinality_summary.csv: cardinalidad 1:N
    """
    exports = {}
    
    # Sources summary
    path = os.path.join(output_dir, "qc_sources_summary.csv")
    df_sources.to_csv(path, index=False)
    exports["qc_sources_summary"] = path
    
    # FK summary
    path = os.path.join(output_dir, "qc_fk_summary.csv")
    df_fk.to_csv(path, index=False)
    exports["qc_fk_summary"] = path
    
    # Unique values
    if len(df_unique) > 0:
        path = os.path.join(output_dir, "qc_unique_values.csv")
        df_unique.to_csv(path, index=False)
        exports["qc_unique_values"] = path
    
    # Cardinality
    if len(df_cardinality) > 0:
        path = os.path.join(output_dir, "qc_cardinality_summary.csv")
        df_cardinality.to_csv(path, index=False)
        exports["qc_cardinality_summary"] = path
    
    return exports


# =============================================================================
# FUNCIÓN 12: print_qc_summary
# =============================================================================

def print_qc_summary(
    df_sources: pd.DataFrame,
    df_fk: pd.DataFrame,
    df_cardinality: pd.DataFrame = None
) -> None:
    """
    Imprime resumen legible del QC en consola.
    """
    print("=" * 65)
    print("📊 QA FINAL DE FUENTES — RESUMEN")
    print("=" * 65)
    
    # Tablas
    print("\n📁 MÉTRICAS POR TABLA")
    print("-" * 40)
    for _, row in df_sources.iterrows():
        dup_status = "✅" if row.get("n_key_duplicates", 0) == 0 else "⚠️"
        print(f"  {row['table']:15} | {row['n_rows']:>8,} filas | dup_key: {dup_status} {row.get('n_key_duplicates', 'N/A')}")
    
    # FK coverage
    print("\n🔗 INTEGRIDAD REFERENCIAL (FK)")
    print("-" * 40)
    for _, row in df_fk.iterrows():
        status = "✅" if row.get("is_ok", False) else "⚠️"
        print(f"  {status} {row['relation']}")
        print(f"     missing: {row.get('missing_fk_count', 0)} ({row.get('missing_fk_pct', 0):.2f}%)")
    
    # Cardinalidad
    if df_cardinality is not None and len(df_cardinality) > 0:
        print("\n📈 CARDINALIDAD (1:N esperado, NO es error)")
        print("-" * 40)
        for _, row in df_cardinality.iterrows():
            print(f"  {row['metric']:20} | min={row['min']} | mean={row['mean']:.1f} | max={row['max']}")
    
    print("\n" + "=" * 65)
