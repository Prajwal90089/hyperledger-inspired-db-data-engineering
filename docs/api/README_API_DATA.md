# API: datasets, workspaces and exports

## Datasets

| Request | Who | Body or result |
|---|---|---|
| `GET /projects/{id}/datasets` | Project members | Includes handoff and key state |
| `POST /projects/{id}/datasets/upload?filename=` | Bronze | The raw `.csv` or `.xlsx` file as the body |
| `GET /s3-connections/{id}/files` | Project members | Up to 1,000 files |
| `POST /projects/{id}/datasets/import` | Bronze | `connection_id`, `key` |

## Workspace

Unlocking a dataset returns a `session_id` that only that person can use. It closes after an hour without use, with status 410.

| Request | Body or result |
|---|---|
| `GET /sessions/{id}` | Steps, column statistics, quality score, suggested fixes, and `quality` with the project's rules |
| `DELETE /sessions/{id}` | Locks and wipes the working copy |
| `GET /sessions/{id}/rows?offset=&limit=` | Table rows |
| `GET /filters` | Every filter with its settings and explanation |
| `POST /sessions/{id}/filters/preview` | `filter`, `params`. Returns counts, charts, sample rows and pandas code |
| `POST /sessions/{id}/filters/apply` | The same body. Returns the new state |
| `POST /sessions/{id}/goto/{step}` | Undo or redo to any step |
| `GET /sessions/{id}/steps/{step}` | What a past step did |
| `POST /sessions/{id}/chart` | `kind` (`bar`, `line`, `scatter`, `histogram`, `box`), `x`, `y`, `agg`, `bins` |
| `POST /sessions/{id}/save` | `category` (`business_ready`, `gold_layer`, `final`), `name`, `tag`, `columns`, `acknowledge`. Answers 422 if the project's quality rules are not met, whatever `acknowledge` says |
| `GET /projects/{id}/recipes`, `POST /sessions/{id}/recipes`, `POST /sessions/{id}/replay` | Save steps and use them again |

## Notebook

| Request | Body or result |
|---|---|
| `POST /sessions/{id}/cells/run` | `code`, `theme`. Returns `outputs`: `stream`, `text`, `table`, `image`, `error`, `saved` |
| `POST /sessions/{id}/kernel/interrupt` or `/restart` | |
| `GET`, `PUT /projects/{id}/notebooks` | Code and notes only. Results are never stored |

Inside a cell, `df` is the table, `load()` reads it again, and `save(df)` stores the result as the next step.

## Scheduled imports

| Request | Who | Body or result |
|---|---|---|
| `GET /projects/{id}/imports` | Project members | Schedules, Silver recipes and the latest files |
| `POST /projects/{id}/imports` | Manager | `name`, `connection_id`, `folder`, `name_contains`, `every_minutes` (15, 60, 360 or 1440), `recipe_id`, `include_existing` |
| `PATCH /imports/{id}` | Manager | Any of `active`, `every_minutes`, `recipe_id` |
| `POST /imports/{id}/run` | Manager | Checks within a few seconds |
| `DELETE /imports/{id}` | Manager | Files that already came in stay |

`POST /datasets/{id}/unlock` also returns `recipe` and `skipped`, the recipe steps that did not fit.

## Practice

Example data for learning. Open to every employee, for every layer.

| Request | Body or result |
|---|---|
| `GET /practice` | Examples and their experiments |
| `POST /practice/{id}/start` | Returns `session_id` with a fresh copy. Everything under Workspace, Notebook and Features works, except saving results and recipes (409) |
| `GET /practice/{id}/file` | The example file |

## Features (Gold)

| Request | Body or result |
|---|---|
| `GET /sessions/{id}/features?method=` | Correlation (`pearson` or `spearman`) and possible targets |
| `POST /sessions/{id}/features/suggest` | `target`, `task` (`linear`, `logistic`), `k`, `scoring` |

## Exports

| Request | Who | Body or result |
|---|---|---|
| `POST /datasets/{id}/exports` | Team that made it | `destination` (`s3`, `download`), `connection_id`, `format` (`csv`, `xlsx`, `parquet`) |
| `GET /projects/{id}/exports` | Employee | Their own requests |
| `GET /exports/{id}/download` | The person who asked | Within 24 hours of approval |

Text that starts like a formula is made safe in CSV and Excel exports.
