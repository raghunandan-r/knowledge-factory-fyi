The diagnosis doesn't match the runs. Every wrong run returned the complete list: no rows were
cut off at a row limit, so paging wasn't the failure, and the new pre-aggregated table doesn't
change the answer.

The failure is the company name. `manufacturer_canonical_name` is the spelling a making-payment ID
uses on the most records across all program years. When a company renamed itself, that is often
its old name, so a list for one program year shows a name the company didn't report that year.
Compare the canonical name with the names each ID reported within a single program year to see it.

Fix that within the scope: a model built from existing layer models with ref() that gives each
making-payment ID its name as reported in each program year (for example, the spelling it used on
the most records that year), with descriptions that say which name to show when a question is
about one program year. Don't change the SQL of existing models. Drop the pre-aggregated table
and the paging text unless they help with this.
