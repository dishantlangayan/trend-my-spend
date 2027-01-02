# SAM resources

`manifest.yaml` lists what `sam config apply` deploys: the toolset `trendmyspend`, the workflows `tms-categorize` and
`tms-analyze-statements`, the agents `tms-steward` and `tms-analyst`, and the entrypoint `tms-statements-dropped`.

- `toolsets/trendmyspend/`: the Python toolset (parsers, SQLite store, categorization, reports, queries).
- `agents/*.yaml.tmpl` and `workflows/*.yaml.tmpl`: templates. Run `python3 scripts/render_sam.py` from the repository root to
  write the `.yaml` files SAM reads (they hold the absolute path of your project folder and are git-ignored).
- `entrypoints/tms-statements-dropped.yaml`: starts `tms-analyze-statements` when an event arrives on
  `tms/statements/dropped/v1`. The payload holds the workflow's inputs, for example `{"month": "2026-09"}`.
  `scripts/watch_statements.py` sends it when statements are dropped.
- `tests/test_synthetic.py`, `tests/test_watcher.py` and `tests/test_app.py`: run the pipeline, the folder watcher and the browser app on
  invented data, no SAM needed.

Deploy from this folder with `sam config plan -m manifest.yaml` then `sam config apply -m manifest.yaml`. Never use `--prune`.
See the top-level `README.md` for setup.
