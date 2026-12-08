-- Every number behind fts_main_past_runs.match_bm25 (DuckDB fts, BM25F, k = 1.2, b = 0.75),
-- one row per (past run, query word, field), over the index tables in docs/memory/<arm>-mem0/.
-- The page runs this in the browser; tests/test_traces.py checks run_score = match_bm25.
-- ? is the search text.
WITH words AS (
    SELECT DISTINCT stem(w, 'english') AS term
    FROM unnest(string_split_regex(lower(strip_accents(?::VARCHAR)),
         '([0-9!@#$%^&*()_+={}\[\]:;<>,.?~\\/\|''''"`-]+)|\s+')) AS t(w)
    WHERE w <> '' AND w NOT IN (SELECT sw FROM stopwords)
),
hits AS (
    SELECT t.docid, t.fieldid, d.term, d.df, count(*) AS tf
    FROM terms t JOIN dict d USING (termid) JOIN words USING (term)
    GROUP BY ALL
),
by_field AS (
    SELECT h.*,
           log((s.num_docs - h.df + 0.5) / (h.df + 0.5) + 1) AS rarity,
           doc.field_lens[h.fieldid + 1] AS field_len,
           s.avg_field_lens[h.fieldid + 1] AS avg_field_len,
           h.tf / (1 - 0.75 + 0.75 * doc.field_lens[h.fieldid + 1] / s.avg_field_lens[h.fieldid + 1])
               AS adjusted_tf
    FROM hits h JOIN docs doc USING (docid) CROSS JOIN stats s
),
by_word AS (
    SELECT docid, term, any_value(rarity) AS rarity, sum(adjusted_tf) AS word_tf
    FROM by_field GROUP BY docid, term
),
scored AS (
    SELECT *, rarity * word_tf * (1.2 + 1) / (word_tf + 1.2) AS word_score FROM by_word
),
by_run AS (
    SELECT docid, sum(word_score) AS run_score FROM scored GROUP BY docid
)
SELECT f.docid, f.term, f.df, f.fieldid, f.tf, f.field_len, f.avg_field_len, f.rarity,
       f.adjusted_tf, w.word_tf, w.word_score, r.run_score
FROM by_field f JOIN scored w USING (docid, term) JOIN by_run r USING (docid)
ORDER BY r.run_score DESC, f.docid, w.word_score DESC, f.fieldid
