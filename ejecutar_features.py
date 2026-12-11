"""
Ejecuta sql/feature_engineering.sql con DuckDB, verifica el resultado
y lo guarda en data/processed/features_clientes.csv.
"""
import sys
import time
from pathlib import Path

import duckdb

ARCHIVO_SQL = Path("sql") / "feature_engineering.sql"
ARCHIVOS_DATOS = [Path("data/raw/clientes.csv"), Path("data/raw/pedidos.csv")]
ARCHIVO_SALIDA = Path("data") / "processed" / "features_clientes.csv"


def main():
    for ruta in ARCHIVOS_DATOS:
        if not ruta.exists():
            print(f"Error: no se encontró {ruta}. Ejecuta primero: python generar_datos.py")
            sys.exit(1)

    consulta = ARCHIVO_SQL.read_text(encoding="utf-8").strip().rstrip(";")
    con = duckdb.connect()  # en memoria

    # La consulta del archivo .sql se registra como vista para poder verificarla
    con.execute(f"CREATE VIEW features AS {consulta}")

    print("=== Dataset de features (una fila por cliente) ===")
    features = con.sql("SELECT * FROM features")
    inicio = time.perf_counter()
    filas = features.fetchall()
    milisegundos = (time.perf_counter() - inicio) * 1000
    features.show()
    print(f"{len(filas)} filas en {milisegundos:.1f} ms")

    print("\n=== Verificación de consistencia ===")
    con.sql("""
        SELECT
            COUNT(*)                                            AS filas,
            COUNT(DISTINCT cliente_id)                          AS clientes_unicos,
            COUNT(*) FILTER (WHERE frequency = 0)               AS clientes_sin_compras,
            COUNT(*) - COUNT(recency_dias)                      AS nulos_recency,
            COUNT(*) - COUNT(monetary)                          AS nulos_monetary,
            COUNT(*) - COUNT(trend_gasto)                       AS nulos_trend,
            COUNT(*) - COUNT(dias_promedio_entre_compras)       AS nulos_dias_entre_compras,
            COUNT(*) FILTER (WHERE frequency < 2)               AS clientes_con_menos_de_2_compras
        FROM features
    """).show()

    print("\n=== Clientes que más bajaron su gasto en el último mes ===")
    con.sql("""
        SELECT cliente_id, recency_dias, frequency, gasto_ultimo_mes, promedio_mensual_12m, trend_gasto
        FROM features
        ORDER BY trend_gasto ASC, cliente_id
        LIMIT 5
    """).show()

    ARCHIVO_SALIDA.parent.mkdir(parents=True, exist_ok=True)
    features.write_csv(str(ARCHIVO_SALIDA))
    print(f"\nGuardado en {ARCHIVO_SALIDA}")
    con.close()


if __name__ == "__main__":
    main()