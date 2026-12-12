# Archive

`2025-static-analyser.html` is the first, browser-only version of the dashboard (2025), kept for the record.

It is **not maintained** and differs from the current standard in three ways:

- It treats c as connection *quality* and divides by it, so worse connection scores higher impact. The current definition is relational impedance, lower is better (DOI 10.5281/zenodo.15763633).
- It loads four scripts from third-party servers (Plotly, D3, pdf.js and Mammoth from public CDNs).
- Its scores have no "what has been tested" statement.

Use `app.py` instead.
