SELECT
    s.s_suppkey,
    s.s_name,
    n.n_name AS nation_name,
    COUNT(DISTINCT p.p_partkey)::BIGINT AS distinct_parts,
    COUNT(*)::BIGINT AS total_lines_shipped,
    CAST(SUM(f.l_extendedprice) AS DECIMAL(18, 2)) AS total_gross_revenue
FROM prod.fct_order_lines f
JOIN raw.supplier s ON f.l_suppkey = s.s_suppkey
JOIN raw.nation n ON s.s_nationkey = n.n_nationkey
JOIN prod.dim_part p ON f.l_partkey = p.p_partkey
GROUP BY 1, 2, 3
