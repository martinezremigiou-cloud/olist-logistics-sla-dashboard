"""
data_processed.py — Capa de Datos Procesados (Limpia)
======================================================

QUÉ HACE ESTE MÓDULO:
Toma las tablas crudas de data_raw/olist/ y genera versiones limpias
en data_processed/olist/ listas para análisis y SQL.

POR QUÉ EXISTE:
Los datos crudos pueden tener:
- Nombres de columnas inconsistentes
- Espacios en blanco en strings
- Tipos de datos incorrectos (fechas como texto)
- Strings vacíos que deberían ser NaN

Este módulo estandariza TODO sin destruir información.

QUÉ NO HACE:
- No elimina filas sin justificación clara
- No imputa valores inventados
- No modifica la estructura de negocio (1:N sigue siendo 1:N)

CÓMO USARLO EN NOTEBOOK:
    import sys
    sys.path.insert(0, "..")
    from src.data_processed import build_processed_layer, run_post_qc
    
    processed = build_processed_layer("../data_raw/olist", "../data_processed/olist")
    qc_results = run_post_qc(processed["tables"])
"""

import os
import glob
import numpy as np
import pandas as pd
from typing import Dict, List, Any, Optional
import re


# =============================================================================
# CONFIGURACIÓN DE TABLAS
# =============================================================================

# Columnas timestamp conocidas (para convertir a datetime)
TIMESTAMP_COLS = [
    "order_purchase_timestamp",
    "order_approved_at",
    "order_delivered_carrier_date",
    "order_delivered_customer_date",
    "order_estimated_delivery_date",
    "shipping_limit_date",
    "review_creation_date",
    "review_answer_timestamp",
]

# Columnas ID que deben ser string (para evitar problemas de join)
ID_COLS = [
    "order_id",
    "customer_id",
    "product_id",
    "seller_id",
    "customer_unique_id",
    "review_id",
    "geolocation_zip_code_prefix",
]

# Llaves únicas por tabla (para detectar duplicados)
TABLE_KEYS = {
    "orders": ["order_id"],
    "customers": ["customer_id"],
    "products": ["product_id"],
    "sellers": ["seller_id"],
    "payments": ["order_id", "payment_sequential"],
    "order_items": ["order_id", "order_item_id"],
    "reviews": ["review_id"],
    "geolocation": None,  # No tiene llave única estricta
}

# Mapeo de nombres de archivo a nombres de tabla
FILE_TO_TABLE = {
    "olist_orders_dataset": "orders",
    "olist_customers_dataset": "customers",
    "olist_products_dataset": "products",
    "olist_sellers_dataset": "sellers",
    "olist_order_payments_dataset": "payments",
    "olist_order_items_dataset": "order_items",
    "olist_order_reviews_dataset": "reviews",
    "olist_geolocation_dataset": "geolocation",
    "product_category_name_translation": "category_translation",
}


# =============================================================================
# FUNCIÓN 1: discover_raw_csvs
# =============================================================================

def discover_raw_csvs(raw_dir: str) -> Dict[str, str]:
    """
    Detecta todos los CSV en un directorio.
    
    QUÉ HACE:
    Escanea el directorio y devuelve un dict con {nombre_tabla: ruta_archivo}.
    
    POR QUÉ EXISTE:
    Permite procesar automáticamente todos los archivos sin hardcodear nombres.
    
    EJEMPLO:
        files = discover_raw_csvs("../data_raw/olist")
        print(files)  # {"orders": "../data_raw/olist/olist_orders_dataset.csv", ...}
    """
    pattern = os.path.join(raw_dir, "*.csv")
    files = glob.glob(pattern)
    
    result = {}
    for filepath in files:
        # Extraer nombre base sin extensión
        basename = os.path.splitext(os.path.basename(filepath))[0]
        
        # Mapear a nombre de tabla
        table_name = FILE_TO_TABLE.get(basename, basename)
        result[table_name] = filepath
    
    return result


# =============================================================================
# FUNCIÓN 2: load_tables
# =============================================================================

def load_tables(raw_dir: str) -> Dict[str, pd.DataFrame]:
    """
    Carga todos los CSV de un directorio en DataFrames.
    
    QUÉ HACE:
    Llama a discover_raw_csvs y carga cada archivo en un DataFrame.
    
    DEVUELVE:
    Dict con {nombre_tabla: DataFrame}.
    """
    files = discover_raw_csvs(raw_dir)
    
    tables = {}
    for table_name, filepath in files.items():
        try:
            df = pd.read_csv(filepath)
            tables[table_name] = df
            print(f"  ✅ {table_name}: {len(df):,} filas, {len(df.columns)} columnas")
        except Exception as e:
            print(f"  ❌ {table_name}: error al cargar - {e}")
    
    return tables


# =============================================================================
# FUNCIÓN 3: standardize_columns
# =============================================================================

def standardize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Normaliza nombres de columnas a snake_case.
    
    QUÉ HACE:
    - Convierte a minúsculas
    - Reemplaza espacios y guiones por _
    - Elimina caracteres especiales
    
    POR QUÉ EXISTE:
    Columnas consistentes facilitan el trabajo en SQL y Python.
    
    EJEMPLO:
        df.columns = ["Order ID", "Customer-Name", "Total$"]
        df = standardize_columns(df)
        print(df.columns)  # ["order_id", "customer_name", "total"]
    """
    def clean_name(name: str) -> str:
        # Minúsculas
        name = str(name).lower()
        # Espacios y guiones a _
        name = re.sub(r'[\s\-]+', '_', name)
        # Solo letras, números y _
        name = re.sub(r'[^a-z0-9_]', '', name)
        # Múltiples _ a uno solo
        name = re.sub(r'_+', '_', name)
        # Quitar _ al inicio y final
        name = name.strip('_')
        return name
    
    df.columns = [clean_name(c) for c in df.columns]
    return df


# =============================================================================
# FUNCIÓN 4: clean_strings
# =============================================================================

def clean_strings(df: pd.DataFrame) -> pd.DataFrame:
    """
    Limpia columnas de texto: strip y '' -> NaN.
    
    QUÉ HACE:
    - Aplica strip() a todas las columnas string
    - Convierte strings vacíos "" a NaN
    
    POR QUÉ EXISTE:
    Espacios en blanco y strings vacíos causan problemas en joins y filtros.
    """
    for col in df.columns:
        if df[col].dtype == 'object':
            # Strip
            df[col] = df[col].apply(lambda x: x.strip() if isinstance(x, str) else x)
            # "" -> NaN
            df[col] = df[col].replace('', np.nan)
    
    return df


# =============================================================================
# FUNCIÓN 5: convert_ids_to_string
# =============================================================================

def convert_ids_to_string(df: pd.DataFrame) -> pd.DataFrame:
    """
    Asegura que columnas ID sean tipo string.
    
    QUÉ HACE:
    Convierte columnas ID conocidas a tipo object (string).
    
    POR QUÉ EXISTE:
    IDs como números pueden causar problemas:
    - 123 vs "123" no hacen match en join
    - ZIP codes con ceros iniciales (01234) pierden el 0
    """
    for col in ID_COLS:
        if col in df.columns:
            df[col] = df[col].astype(str).replace('nan', np.nan)
    
    return df


# =============================================================================
# FUNCIÓN 6: convert_timestamps
# =============================================================================

def convert_timestamps(df: pd.DataFrame) -> pd.DataFrame:
    """
    Convierte columnas timestamp a datetime.
    
    QUÉ HACE:
    Parsea columnas de fecha/hora conocidas a tipo datetime64.
    Usa errors='coerce' para convertir valores inválidos a NaT.
    
    POR QUÉ EXISTE:
    Fechas como texto no permiten operaciones temporales.
    """
    for col in TIMESTAMP_COLS:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors='coerce')
    
    return df


# =============================================================================
# FUNCIÓN 7: handle_duplicates
# =============================================================================

def handle_duplicates(
    df: pd.DataFrame, 
    table_name: str
) -> tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Maneja duplicados según la llave de cada tabla.
    
    QUÉ HACE:
    - Para tablas con llave única (orders, customers, etc.): detecta y elimina duplicados (keep='first')
    - Para tablas 1:N (payments, order_items): solo reporta si hay duplicados en llave compuesta
    - Para geolocation: no hace nada (no tiene llave única)
    
    DEVUELVE:
    (df_limpio, info_dict) donde info_dict tiene n_original, n_final, n_removed
    
    DECISIÓN:
    Eliminar duplicados en tablas con llave única es seguro porque:
    - Si hay 2 clientes con mismo customer_id, es error de datos
    - Mantenemos el primero para no perder información
    """
    key_cols = TABLE_KEYS.get(table_name)
    
    info = {
        "table": table_name,
        "key_cols": ",".join(key_cols) if key_cols else "none",
        "n_original": len(df),
        "n_duplicates": 0,
        "n_removed": 0,
        "action": "none",
    }
    
    if key_cols is None:
        # No tiene llave única (ej: geolocation)
        info["action"] = "no_key_defined"
        return df, info
    
    # Verificar columnas existen
    missing = [c for c in key_cols if c not in df.columns]
    if missing:
        info["action"] = f"missing_cols: {missing}"
        return df, info
    
    # Contar duplicados
    n_dup = df.duplicated(subset=key_cols, keep='first').sum()
    info["n_duplicates"] = n_dup
    
    if n_dup > 0:
        if table_name in ["payments", "order_items"]:
            # Tablas 1:N: solo reportar, no eliminar
            info["action"] = "1:N_reported_only"
        else:
            # Tablas 1:1: eliminar duplicados
            df = df.drop_duplicates(subset=key_cols, keep='first')
            info["n_removed"] = n_dup
            info["action"] = "duplicates_removed"
    
    info["n_final"] = len(df)
    return df, info


# =============================================================================
# FUNCIÓN 8: clean_table
# =============================================================================

def clean_table(df: pd.DataFrame, table_name: str) -> tuple[pd.DataFrame, Dict]:
    """
    Aplica todas las reglas de limpieza a una tabla.
    
    QUÉ HACE:
    1. Estandariza nombres de columnas
    2. Limpia strings (strip, '' -> NaN)
    3. Convierte IDs a string
    4. Convierte timestamps a datetime
    5. Maneja duplicados según la tabla
    
    DEVUELVE:
    (df_limpio, metadata) con información de lo que se hizo.
    """
    # 1. Columnas
    df = standardize_columns(df)
    
    # 2. Strings
    df = clean_strings(df)
    
    # 3. IDs
    df = convert_ids_to_string(df)
    
    # 4. Timestamps
    df = convert_timestamps(df)
    
    # 5. Duplicados
    df, dup_info = handle_duplicates(df, table_name)
    
    metadata = {
        "table": table_name,
        "n_rows": len(df),
        "n_cols": len(df.columns),
        "duplicates": dup_info,
    }
    
    return df, metadata


# =============================================================================
# FUNCIÓN 9: build_processed_layer
# =============================================================================

def build_processed_layer(
    raw_dir: str, 
    out_dir: str,
    export: bool = True,
) -> Dict[str, Any]:
    """
    Procesa todas las tablas y las exporta a data_processed/.
    
    QUÉ HACE:
    1. Descubre todos los CSV en raw_dir
    2. Carga cada uno
    3. Aplica limpieza
    4. Exporta a out_dir (si export=True)
    
    EJEMPLO:
        result = build_processed_layer("../data_raw/olist", "../data_processed/olist")
        print(result["tables"].keys())
        print(result["exports"])
    
    DEVUELVE:
    Dict con:
    - "tables": {nombre: df_limpio}
    - "metadata": lista de info por tabla
    - "exports": {nombre: path} de archivos creados
    """
    print("=" * 60)
    print("📦 CONSTRUYENDO CAPA PROCESSED")
    print("=" * 60)
    
    # Crear directorio si no existe
    if export and not os.path.exists(out_dir):
        os.makedirs(out_dir)
        print(f"📁 Creado directorio: {out_dir}")
    
    # Cargar tablas
    print("\n📥 Cargando tablas...")
    raw_tables = load_tables(raw_dir)
    
    # Procesar cada tabla
    print("\n🧹 Procesando...")
    processed_tables = {}
    metadata_list = []
    exports = {}
    
    for table_name, df in raw_tables.items():
        df_clean, meta = clean_table(df.copy(), table_name)
        processed_tables[table_name] = df_clean
        metadata_list.append(meta)
        
        action = meta["duplicates"]["action"]
        removed = meta["duplicates"]["n_removed"]
        print(f"  ✅ {table_name}: {len(df_clean):,} filas | action={action} | removed={removed}")
        
        # Exportar
        if export:
            filename = f"{table_name}.csv"
            filepath = os.path.join(out_dir, filename)
            df_clean.to_csv(filepath, index=False)
            exports[table_name] = filepath
    
    print(f"\n📤 Exportados {len(exports)} archivos a {out_dir}")
    print("=" * 60)
    
    return {
        "tables": processed_tables,
        "metadata": metadata_list,
        "exports": exports,
    }


# =============================================================================
# FUNCIÓN 10: run_post_qc
# =============================================================================

def run_post_qc(tables: Dict[str, pd.DataFrame]) -> Dict[str, pd.DataFrame]:
    """
    Ejecuta QA sobre las tablas procesadas.
    
    QUÉ HACE:
    Replica los checks de data_qc.py pero sobre la capa processed:
    - Resumen por tabla (shape, nulos)
    - Duplicados en llaves correctas
    - FK coverage
    - Cardinalidad 1:N
    
    DEVUELVE:
    Dict con DataFrames de QC.
    """
    # Importar funciones de data_qc
    try:
        from src import data_qc as qc
    except ImportError:
        # Si se ejecuta desde notebook
        import data_qc as qc
    
    # Ejecutar checks
    df_sources = qc.run_qc_sources(tables)
    df_fk = qc.run_fk_qc(tables)
    df_unique = qc.run_unique_values(tables)
    df_card = qc.run_cardinality_qc(tables)
    
    return {
        "sources": df_sources,
        "fk": df_fk,
        "unique_values": df_unique,
        "cardinality": df_card,
    }


# =============================================================================
# FUNCIÓN 11: export_post_qc
# =============================================================================

def export_post_qc(
    qc_results: Dict[str, pd.DataFrame],
    output_dir: str = "reports",
) -> Dict[str, str]:
    """
    Exporta los resultados de QC post-processed a CSV.
    
    ARCHIVOS GENERADOS:
    - processed_qc_sources_summary.csv
    - processed_qc_fk_summary.csv
    - processed_qc_unique_values.csv
    - processed_qc_cardinality_summary.csv
    """
    exports = {}
    
    file_mapping = {
        "sources": "processed_qc_sources_summary.csv",
        "fk": "processed_qc_fk_summary.csv",
        "unique_values": "processed_qc_unique_values.csv",
        "cardinality": "processed_qc_cardinality_summary.csv",
    }
    
    for key, filename in file_mapping.items():
        if key in qc_results and isinstance(qc_results[key], pd.DataFrame):
            if len(qc_results[key]) > 0:
                path = os.path.join(output_dir, filename)
                qc_results[key].to_csv(path, index=False)
                exports[key] = path
    
    return exports


# =============================================================================
# FUNCIÓN 12: print_processed_summary
# =============================================================================

def print_processed_summary(result: Dict[str, Any]) -> None:
    """
    Imprime resumen legible del procesamiento.
    """
    print("\n" + "=" * 60)
    print("📊 RESUMEN CAPA PROCESSED")
    print("=" * 60)
    
    for meta in result.get("metadata", []):
        table = meta["table"]
        n_rows = meta["n_rows"]
        action = meta["duplicates"]["action"]
        removed = meta["duplicates"]["n_removed"]
        
        status = "✅" if removed == 0 else "⚠️"
        print(f"{status} {table:20} | {n_rows:>8,} filas | removed={removed}")
    
    print("\n📁 Archivos exportados:")
    for name, path in result.get("exports", {}).items():
        exists = "✅" if os.path.exists(path) else "❌"
        print(f"  {exists} {name}: {path}")
