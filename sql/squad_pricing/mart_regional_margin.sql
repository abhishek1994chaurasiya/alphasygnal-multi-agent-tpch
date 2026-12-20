SELECT
    c.region_name,
    EXTRACT(YEAR FROM f.o_orderdate)::BIGINT AS order_year,
    COUNT(*)::BIGINT AS line_count,
    CAST(SUM(f.l_extendedprice) AS DECIMAL(18, 2)) AS gross_revenue,
    CAST(SUM(f.net_revenue) AS DECIMAL(18, 2)) AS net_revenue
FROM prod.fct_order_lines f
JOIN prod.dim_customer c ON f.o_custkey = c.c_custkey
GROUP BY 1, 2
