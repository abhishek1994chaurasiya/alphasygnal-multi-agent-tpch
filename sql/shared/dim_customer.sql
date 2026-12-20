SELECT
    c.c_custkey,
    c.c_name,
    c.c_mktsegment,
    c.c_acctbal,
    n.n_name AS nation_name,
    r.r_name AS region_name
FROM raw.customer c
JOIN raw.nation n ON c.c_nationkey = n.n_nationkey
JOIN raw.region r ON n.n_regionkey = r.r_regionkey
