# Ingeniería de features con SQL para predicción de churn

Consulta SQL que transforma el historial de pedidos de un e-commerce en un dataset
de features con una fila por cliente, listo para entrenar un modelo de predicción
de abandono (churn). Motor: DuckDB.

## Cómo ejecutarlo

Requiere Python 3.11 o superior.

**Windows (PowerShell):**

    py -3.11 -m venv .venv --upgrade-deps
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt
    python ejecutar_features.py

**Linux / macOS:**

    python3 -m venv .venv --upgrade-deps
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    python ejecutar_features.py

Los datos ya están incluidos en el repositorio. Para regenerarlos (opcional):

    python generar_datos.py

Resultado: `data/processed/features_clientes.csv`, con 500 filas (una por cliente).
Tiempo de ejecución de la consulta: 114 ms.

## Estructura

| Archivo | Contenido |
|---|---|
| `sql/feature_engineering.sql` | Consulta principal con todas las features |
| `ejecutar_features.py` | Ejecuta la consulta con DuckDB, la verifica y guarda el resultado |
| `generar_datos.py` | Genera el dataset de entrada |
| `data/raw/` | Datos de entrada: `clientes.csv` y `pedidos.csv` |
| `data/processed/features_clientes.csv` | Dataset de features resultante |

## Datos

Dataset sintético generado con `generar_datos.py` (semilla fija, reproducible):

- `clientes.csv`: 500 clientes (id, fecha de registro, canal de registro).
- `pedidos.csv`: 8.669 pedidos (id, cliente, fecha, monto, estado).

Incluye a propósito los casos de un dataset real: clientes que nunca compraron,
clientes que dejaron de comprar, pedidos cancelados, pedidos sin monto y pedidos
posteriores a la fecha de corte.

## Fecha de corte

Todas las features se calculan al **2026-01-01**. Los pedidos desde esa fecha se
excluyen para no usar información del futuro (data leakage).

## Features generadas

Recency, Frequency y Monetary forman el modelo **RFM**, un enfoque clásico de marketing
para describir a los clientes según hace cuánto compraron, con qué frecuencia y cuánto
gastaron. A estas tres se suma Trend, que mide si el gasto reciente sube o baja.

| Feature | Lógica SQL | Por qué sirve para predecir churn |
|---|---|---|
| `recency_dias` | Días desde el último pedido hasta la fecha de corte (`date_diff`) | A más días sin comprar, mayor riesgo de abandono |
| `frequency` | `COUNT(DISTINCT pedido_id)` | El hábito de compra frecuente indica fidelidad |
| `monetary` | `SUM(monto_total)` | Valor del cliente: ayuda a priorizar a quién retener |
| `ticket_promedio` | `monetary / frequency` | Gasto típico por compra |
| `monto_ultimo_pedido` | Pedido con `ROW_NUMBER() OVER (PARTITION BY cliente_id ORDER BY fecha_pedido DESC)` = 1 | Una última compra menor a lo habitual puede anticipar el abandono |
| `dias_promedio_entre_compras` | Promedio de los días entre pedidos, con `LAG(fecha_pedido) OVER (PARTITION BY cliente_id ORDER BY fecha_pedido)` | Su ritmo habitual: una recency muy superior a este valor es una señal de alerta |
| `gasto_ultimo_mes` | Gasto en diciembre de 2025 | Actividad más reciente |
| `promedio_mensual_12m` | `AVG(gasto_mes) OVER (PARTITION BY cliente_id ORDER BY mes ROWS BETWEEN 12 PRECEDING AND 1 PRECEDING)` | Gasto mensual habitual del último año |
| `trend_gasto` | `gasto_ultimo_mes - promedio_mensual_12m` | Negativo: el cliente gasta menos que lo habitual |
| `antiguedad_dias` | Días desde el registro hasta la fecha de corte | Contexto para interpretar recency y frequency |

La consulta usa tres funciones de ventana (`ROW_NUMBER`, `LAG` y `AVG OVER`) y está
organizada en CTEs, un paso por cada etapa del cálculo.

## Decisiones de limpieza y nulos

- **Pedidos válidos:** solo se consideran los pedidos completados, con monto y
  anteriores a la fecha de corte.
- **Todos los clientes en el dataset:** la consulta parte de la tabla de clientes con
  `LEFT JOIN`, así que los 46 clientes que nunca compraron están incluidos.
- **Clientes sin compras:** `frequency`, `monetary`, `ticket_promedio` y
  `monto_ultimo_pedido` valen 0.
- **Recency de un cliente sin compras:** son los días desde su registro. Un 0 diría
  "compró hoy", lo contrario de la realidad.
- **Trend sin sesgos:**
  - el promedio histórico es el de los 12 meses anteriores al último mes, no toda la
    historia, porque lo que un cliente compraba hace años dice poco de su hábito actual;
  - los meses sin compras cuentan como 0 (grilla cliente × mes);
  - el último mes no se incluye en su propio promedio.
- **`dias_promedio_entre_compras` queda en NULL** para los 54 clientes con menos de
  2 compras: no existe ningún intervalo que medir, y cualquier valor sería inventado.

## Verificación

| Control | Resultado |
|---|---|
| Filas del dataset | 500 |
| Clientes únicos | 500 (sin duplicados por los JOIN) |
| Clientes sin compras incluidos | 46 |
| Nulos en recency, monetary y trend | 0 |
| Nulos en `dias_promedio_entre_compras` | 54 |
| Clientes con menos de 2 compras | 54 (coincide con los nulos anteriores) |

## Interpretación de las features

- **Las features se leen juntas.** Un `trend_gasto` de 0 puede significar un cliente
  estable o uno que no compró en todo el año: la diferencia la marca `recency_dias`.
- **Ejemplo de riesgo de churn:** los 5 clientes con mayor caída de gasto (clientes
  346, 312, 491, 125 y 445) tenían entre 17 y 44 pedidos y un gasto mensual promedio
  de entre 23.998 y 37.162, pero no compraron nada en diciembre de 2025. Son clientes
  valiosos que dejaron de comprar recientemente: el perfil que un modelo de churn debe
  detectar a tiempo.