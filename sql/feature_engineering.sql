-- =====================================================================
-- Feature engineering de clientes para predicción de abandono (churn)
-- Motor: DuckDB. Resultado: una fila por cliente.
-- Fecha de corte: 2026-01-01. Los pedidos desde esa fecha se ignoran.
-- =====================================================================

WITH parametros AS (
    SELECT
        DATE '2026-01-01' AS fecha_corte,   -- el "hoy" del modelo
        DATE '2025-12-01' AS ultimo_mes     -- mes cuya tendencia se mide
),

clientes AS (
    SELECT cliente_id, fecha_registro, canal_registro
    FROM read_csv('data/raw/clientes.csv')
),

-- 1. Pedidos válidos: completados, con monto y anteriores a la fecha de corte
pedidos_validos AS (
    SELECT pe.pedido_id, pe.cliente_id, pe.fecha_pedido, pe.monto_total
    FROM read_csv('data/raw/pedidos.csv') AS pe
    CROSS JOIN parametros AS pa
    WHERE pe.estado = 'completado'
      AND pe.monto_total IS NOT NULL
      AND pe.fecha_pedido < pa.fecha_corte
),

-- 2. Funciones de ventana a nivel de pedido
pedidos_con_ventanas AS (
    SELECT
        pedido_id,
        cliente_id,
        fecha_pedido,
        monto_total,
        -- 1 = el pedido más reciente de cada cliente
        ROW_NUMBER() OVER (
            PARTITION BY cliente_id
            ORDER BY fecha_pedido DESC, pedido_id DESC
        ) AS orden_desde_ultimo,
        -- días transcurridos desde el pedido anterior del mismo cliente
        date_diff(
            'day',
            LAG(fecha_pedido) OVER (PARTITION BY cliente_id ORDER BY fecha_pedido, pedido_id),
            fecha_pedido
        ) AS dias_desde_pedido_anterior
    FROM pedidos_validos
),

-- 3. Métricas por cliente (solo clientes con al menos un pedido válido)
metricas_pedidos AS (
    SELECT
        cliente_id,
        MAX(fecha_pedido)                                          AS fecha_ultimo_pedido,
        COUNT(DISTINCT pedido_id)                                  AS frequency,
        SUM(monto_total)                                           AS monetary,
        AVG(dias_desde_pedido_anterior)                            AS dias_promedio_entre_compras,
        MAX(CASE WHEN orden_desde_ultimo = 1 THEN monto_total END) AS monto_ultimo_pedido
    FROM pedidos_con_ventanas
    GROUP BY cliente_id
),

-- 4. Los 13 meses de la tendencia: diciembre 2024 a diciembre 2025
meses AS (
    SELECT CAST(mes AS DATE) AS mes
    FROM generate_series(DATE '2024-12-01', DATE '2025-12-01', INTERVAL 1 MONTH) AS serie(mes)
),

-- 5. Gasto de cada cliente en cada mes; los meses sin compras valen 0
gasto_mensual AS (
    SELECT
        g.cliente_id,
        g.mes,
        COALESCE(SUM(pv.monto_total), 0) AS gasto_mes
    FROM (SELECT c.cliente_id, m.mes FROM clientes AS c CROSS JOIN meses AS m) AS g
    LEFT JOIN pedidos_validos AS pv
           ON pv.cliente_id = g.cliente_id
          AND CAST(date_trunc('month', pv.fecha_pedido) AS DATE) = g.mes
    GROUP BY g.cliente_id, g.mes
),

-- 6. Promedio de los 12 meses anteriores a cada mes (sin incluir el propio mes)
tendencia AS (
    SELECT
        cliente_id,
        mes,
        gasto_mes,
        AVG(gasto_mes) OVER (
            PARTITION BY cliente_id
            ORDER BY mes
            ROWS BETWEEN 12 PRECEDING AND 1 PRECEDING
        ) AS promedio_mensual_12m
    FROM gasto_mensual
),

-- 7. Nos quedamos con la fila del último mes (el filtro va después de la ventana)
tendencia_ultimo_mes AS (
    SELECT
        tn.cliente_id,
        tn.gasto_mes                           AS gasto_ultimo_mes,
        tn.promedio_mensual_12m,
        tn.gasto_mes - tn.promedio_mensual_12m AS trend_gasto
    FROM tendencia AS tn
    CROSS JOIN parametros AS pa
    WHERE tn.mes = pa.ultimo_mes
)

-- 8. Dataset final: TODOS los clientes, aunque no hayan comprado nunca
SELECT
    c.cliente_id,
    c.canal_registro,
    date_diff('day', c.fecha_registro, pa.fecha_corte)                  AS antiguedad_dias,
    COALESCE(date_diff('day', mp.fecha_ultimo_pedido, pa.fecha_corte),
             date_diff('day', c.fecha_registro, pa.fecha_corte))        AS recency_dias,
    COALESCE(mp.frequency, 0)                                           AS frequency,
    ROUND(COALESCE(mp.monetary, 0), 2)                                  AS monetary,
    ROUND(COALESCE(mp.monetary / mp.frequency, 0), 2)                   AS ticket_promedio,
    ROUND(COALESCE(mp.monto_ultimo_pedido, 0), 2)                       AS monto_ultimo_pedido,
    ROUND(mp.dias_promedio_entre_compras, 1)                            AS dias_promedio_entre_compras,
    ROUND(tu.gasto_ultimo_mes, 2)                                       AS gasto_ultimo_mes,
    ROUND(tu.promedio_mensual_12m, 2)                                   AS promedio_mensual_12m,
    ROUND(tu.trend_gasto, 2)                                            AS trend_gasto
FROM clientes AS c
CROSS JOIN parametros AS pa
LEFT JOIN metricas_pedidos     AS mp ON mp.cliente_id = c.cliente_id
LEFT JOIN tendencia_ultimo_mes AS tu ON tu.cliente_id = c.cliente_id
ORDER BY c.cliente_id