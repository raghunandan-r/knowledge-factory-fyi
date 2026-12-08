-- Gold: per-run behavior features and the trap rules. Run by traces/build.py after silver.
-- The rules were written once from the trap definitions in PLAN.md §5 and scored against the
-- hand labels in eval/taxonomy.md (traces/score.py); they were not tuned to those labels.

-- A column counted as an Open Payments recipient: profile ID (the right key for physicians and
-- NPPs) or their NPI column. Part D and NPPES `npi` columns don't count: there NPI is the only
-- key. (First scoring counted any `npi` column and labelled every Part D miss ENTITY; fixed
-- 2026-12-04 before the memory runs.)
CREATE MACRO gold.person_key(col) AS CASE
    WHEN col LIKE '%profile_id%' THEN 'profile_id'
    WHEN col LIKE '%recipient\_npi' ESCAPE '\' OR col LIKE '%physician\_npi' ESCAPE '\'
      OR col LIKE '%investigator%npi' OR col LIKE 'pi\_%\_npi' ESCAPE '\' THEN 'npi'
END;

-- The last name part of every column reference inside a piece of AST JSON.
CREATE MACRO gold.column_refs(j) AS
    regexp_extract_all(j::VARCHAR, '"column_names":\[(?:"[^"]*",)*"([^"]*)"\]', 1);

-- Product slots 1-5 named in raw columns (..._medical_supply_3) or layer columns (product_3_name).
CREATE MACRO gold.product_slots(s) AS
    list_distinct(regexp_extract_all(lower(s), '(?:medical_supply_|product_)([1-5])(?:[^0-9]|$)', 1));

-- A filter that keeps physicians only: recipient type = / IN (... '...physician').
CREATE MACRO gold.physician_filter(s) AS
    regexp_matches(lower(s), 'recipient_type\s*(=|in\s*\(|ilike|like)\s*''(covered recipient )?physicians?''');

-- Every object node of every parsed SQL call. A recursive walk over the json_serialize_sql
-- tree: objects expand to their values, arrays to their elements; scalars stop the walk.
CREATE TABLE gold.ast_nodes AS
WITH RECURSIVE walk(pilot, arm, run, qid, seq, node) AS (
    SELECT pilot, arm, run, qid, seq, ast -> '$.statements'
    FROM silver.sql_calls
    WHERE parsed
    UNION ALL
    SELECT w.pilot, w.arm, w.run, w.qid, w.seq, c.v
    FROM walk w, LATERAL (
        SELECT json_extract(w.node, '$."' || k || '"') AS v
        FROM unnest(CASE WHEN json_type(w.node) = 'OBJECT' THEN json_keys(w.node)
                         ELSE []::VARCHAR[] END) AS _(k)
        UNION ALL
        SELECT e
        FROM unnest(CASE WHEN json_type(w.node) = 'ARRAY' THEN w.node::JSON[]
                         ELSE []::JSON[] END) AS _(e)
    ) c
    WHERE json_type(c.v) IN ('OBJECT', 'ARRAY')
)
SELECT pilot, arm, run, qid, seq, node ->> 'type' AS node_type, node
FROM walk
WHERE json_type(node) = 'OBJECT'
  AND node ->> 'type' IN ('FUNCTION', 'BASE_TABLE', 'SELECT_NODE');

-- Per SQL call: tables read, columns counted distinct, columns grouped by.
CREATE TABLE gold.sql_features AS
WITH per_node AS (
    SELECT pilot, arm, run, qid, seq,
        CASE WHEN node_type = 'BASE_TABLE'
             THEN concat_ws('.', nullif(node ->> 'schema_name', ''), node ->> 'table_name') END
            AS table_read,
        CASE WHEN node_type = 'FUNCTION' AND node ->> 'function_name' = 'count'
                  AND (node ->> 'distinct')::BOOLEAN
             THEN gold.column_refs(node -> 'arguments') END AS distinct_cols,
        CASE WHEN node_type = 'SELECT_NODE'
             THEN gold.column_refs(node -> '$.groups.group_expressions') END AS group_cols
    FROM gold.ast_nodes
)
SELECT
    s.pilot, s.arm, s.run, s.qid, s.split, s.seq, s.tool, s.is_error, s.parsed, s.sql_text,
    coalesce(list_distinct(list(p.table_read) FILTER (p.table_read IS NOT NULL)), [])
        AS tables_read,
    coalesce(list_distinct(flatten(list(p.distinct_cols) FILTER (p.distinct_cols IS NOT NULL))), [])
        AS distinct_cols,
    coalesce(list_distinct(flatten(list(p.group_cols) FILTER (p.group_cols IS NOT NULL))), [])
        AS group_cols
FROM silver.sql_calls s
LEFT JOIN per_node p USING (pilot, arm, run, qid, seq)
GROUP BY ALL;

-- Per run: what the agent counted and filtered, over all its SQL, and in its last SQL.
CREATE TABLE gold.run_features AS
WITH calls AS (
    SELECT *,
        list_distinct(list_filter(
            list_transform(distinct_cols || group_cols, lambda c: gold.person_key(c)),
            lambda k: k IS NOT NULL)) AS keys,
        list_filter(group_cols, lambda c: c LIKE '%\_name' ESCAPE '\'
                                 AND c NOT LIKE '%recipient%' AND c NOT LIKE '%drug%') AS name_groups,
        list_filter(group_cols, lambda c: c LIKE '%making_payment_id' OR c LIKE '%hospital_id'
                                 OR c LIKE '%hospital_ccn' OR c LIKE '%manufacturer_id')
            AS id_groups
    FROM gold.sql_features
    WHERE NOT is_error
),
last_key AS (  -- the last successful call that counted or grouped people
    SELECT pilot, arm, run, qid,
        arg_max(keys, seq) AS final_keys
    FROM calls WHERE len(keys) > 0
    GROUP BY ALL
),
agg AS (
    SELECT pilot, arm, run, qid,
        count(*) AS n_sql,
        list_distinct(flatten(list(keys))) AS keys_counted,
        list_distinct(flatten(list(gold.product_slots(sql_text)))) AS product_slots,
        bool_or(list_has_any(tables_read, ['bridge_payment_products', 'payment_products'])
                OR sql_text ILIKE '%unnest%product%') AS product_table,
        bool_or(sql_text ILIKE '%number_of_payments%') AS uses_payment_count,
        bool_or(gold.physician_filter(sql_text)) AS physician_filter,
        bool_or(len(name_groups) > 0 AND len(id_groups) = 0) AS groups_by_name_only,
        arg_max(sql_text, seq) AS final_sql,
        list_distinct(flatten(list(tables_read))) AS tables_read
    FROM calls
    GROUP BY ALL
)
SELECT
    r.pilot, r.arm, r.run, r.qid, r.split, r.correct, r.turns, r.cost_usd, r.n_flags,
    coalesce(a.n_sql, 0) AS n_sql,
    coalesce(a.keys_counted, []) AS keys_counted,
    CASE WHEN l.final_keys IS NULL THEN NULL
         WHEN list_contains(l.final_keys, 'profile_id') AND list_contains(l.final_keys, 'npi')
             THEN 'both'
         ELSE l.final_keys[1] END AS final_key,
    coalesce(a.product_slots, []) AS product_slots,
    coalesce(a.product_table, false) AS product_table,
    coalesce(a.uses_payment_count, false) AS uses_payment_count,
    coalesce(a.physician_filter, false) AS physician_filter,
    coalesce(a.groups_by_name_only, false) AS groups_by_name_only,
    a.final_sql,
    coalesce(a.tables_read, []) AS tables_read,
    q.question
FROM silver.runs r
JOIN bronze.questions q USING (qid)
LEFT JOIN agg a USING (pilot, arm, run, qid)
LEFT JOIN last_key l USING (pilot, arm, run, qid);

-- The trap rules: a guess at the trap a run fell into, from its behavior and the question text
-- (what the agent was shown), never from the question's tags. First match wins.
CREATE TABLE gold.trap_guess AS
SELECT *,
    CASE
        WHEN final_key = 'npi' THEN 'ENTITY'
        WHEN groups_by_name_only THEN 'ENTITY'
        WHEN len(product_slots) BETWEEN 1 AND 4 AND NOT product_table THEN 'WIDE'
        WHEN regexp_matches(lower(question), '\bphysicians?\b')
             AND NOT regexp_matches(lower(question), 'non-physician|all recipients|teaching')
             AND NOT physician_filter THEN 'RTYPE'
        WHEN regexp_matches(lower(question), 'average|mean|median|per payment|how many payments|number of payments|transfers')
             AND NOT uses_payment_count THEN 'GRAIN'
    END AS guess
FROM gold.run_features;
