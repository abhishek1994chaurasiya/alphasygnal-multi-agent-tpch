SELECT
    l.l_orderkey,
    l.l_linenumber,
    l.l_partkey,
    l.l_suppkey,
    o.o_custkey,
    o.o_orderdate,
    o.o_orderstatus,
    l.l_quantity,
    l.l_extendedprice,
    l.l_discount,
    l.l_tax,
    CAST(l.l_extendedprice * (1 - l.l_discount) AS DECIMAL(18, 2)) AS net_revenue
FROM raw.lineitem l
JOIN raw.orders o ON l.l_orderkey = o.o_orderkey
