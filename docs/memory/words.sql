-- The search text as the index reads it, for display: the same split, stopword and stemming
-- rules as bm25.sql, one row per piece in order, with how many past runs hold its stem.
-- ? is the search text.
WITH t AS (
    SELECT string_split_regex(lower(strip_accents(?::VARCHAR)),
           '([0-9!@#$%^&*()_+={}\[\]:;<>,.?~\\/\|''''"`-]+)|\s+') AS ws
),
w AS (SELECT i AS pos, ws[i] AS word FROM t, range(1, len(ws) + 1) AS r(i))
SELECT pos, word, word IN (SELECT sw FROM stopwords) AS stop, stem(word, 'english') AS term, d.df
FROM w LEFT JOIN dict d ON d.term = stem(w.word, 'english')
WHERE word <> ''
ORDER BY pos
