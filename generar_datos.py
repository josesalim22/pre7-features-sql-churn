"""
Genera un dataset sintético de e-commerce (clientes y pedidos) para practicar
feature engineering con SQL. Usa una semilla fija: siempre produce los mismos datos.

Incluye a propósito los casos que un dataset real trae:
- clientes que nunca compraron
- clientes que dejaron de comprar (abandono)
- pedidos cancelados y pedidos sin monto
- pedidos posteriores a la fecha de corte (2026-01-01)
"""
from pathlib import Path

import numpy as np
import pandas as pd

SEMILLA = 42
N_CLIENTES = 500
FIN_DATOS = pd.Timestamp("2026-01-15")   # hay pedidos después de la fecha de corte
CARPETA = Path("data") / "raw"

rng = np.random.default_rng(SEMILLA)


def generar_clientes():
    inicio, fin = pd.Timestamp("2022-01-01"), pd.Timestamp("2024-11-30")
    dias = rng.integers(0, (fin - inicio).days + 1, N_CLIENTES)
    return pd.DataFrame({
        "cliente_id": np.arange(1, N_CLIENTES + 1),
        "fecha_registro": (inicio + pd.to_timedelta(dias, unit="D")).date,
        "canal_registro": rng.choice(["web", "app"], N_CLIENTES, p=[0.6, 0.4]),
    })


def generar_pedidos(clientes):
    filas = []
    perfiles = rng.choice(["sin_compras", "abandono", "activo"], len(clientes), p=[0.10, 0.30, 0.60])
    for cliente, perfil in zip(clientes.itertuples(), perfiles):
        if perfil == "sin_compras":
            continue
        inicio = pd.Timestamp(cliente.fecha_registro)
        if perfil == "abandono":
            limite = pd.Timestamp("2025-09-30")
            fin = inicio + (limite - inicio) * rng.uniform(0.2, 1.0)
        else:
            fin = FIN_DATOS
        meses = max((fin - inicio).days / 30, 1)
        cantidad = max(1, rng.poisson(meses * rng.uniform(0.3, 1.2)))
        dias = rng.integers(0, max((fin - inicio).days, 1) + 1, cantidad)
        for fecha in inicio + pd.to_timedelta(dias, unit="D"):
            filas.append({
                "cliente_id": cliente.cliente_id,
                "fecha_pedido": fecha.date(),
                "monto_total": round(float(rng.lognormal(9.5, 0.6)), 2),
                "estado": rng.choice(["completado", "cancelado"], p=[0.92, 0.08]),
            })

    pedidos = pd.DataFrame(filas).sort_values(["fecha_pedido", "cliente_id"], ignore_index=True)
    pedidos.insert(0, "pedido_id", np.arange(1, len(pedidos) + 1))
    sin_monto = rng.random(len(pedidos)) < 0.01           # 1% de pedidos sin monto
    pedidos.loc[sin_monto, "monto_total"] = np.nan
    return pedidos


def main():
    CARPETA.mkdir(parents=True, exist_ok=True)
    clientes = generar_clientes()
    pedidos = generar_pedidos(clientes)
    clientes.to_csv(CARPETA / "clientes.csv", index=False)
    pedidos.to_csv(CARPETA / "pedidos.csv", index=False)
    print(f"Listo: {len(clientes)} clientes y {len(pedidos)} pedidos guardados en {CARPETA}")


if __name__ == "__main__":
    main()