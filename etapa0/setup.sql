-- Abra o DuckDB a partir desta pasta com:  duckdb -init setup.sql
-- Cria as tabelas "cruas": tudo como texto, igual a um CSV recém-chegado no S3.
CREATE OR REPLACE VIEW vendas_raw AS SELECT * FROM read_csv('dados/vendas_aurora.csv', header=true, all_varchar=true);
CREATE OR REPLACE VIEW precos_raw AS SELECT * FROM read_csv('dados/precos_concorrentes.csv', header=true, all_varchar=true);
CREATE OR REPLACE VIEW produtos   AS SELECT * FROM read_csv('dados/produtos.csv', header=true, all_varchar=true);
