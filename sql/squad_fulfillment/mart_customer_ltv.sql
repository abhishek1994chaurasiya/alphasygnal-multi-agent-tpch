SELECT
    c.c_custkey,
    c.region_name,
    c.c_mktsegment,
    COUNT(DISTINCT f.l_orderkey)::BIGINT AS order_count,
    CAST(SUM(f.net_revenue) AS DECIMAL(18, 2)) AS lifetime_net_revenue
FROM prod.fct_order_lines f
JOIN prod.dim_customer c ON f.o_custkey = c.c_custkey
GROUP BY 1, 2, 3
