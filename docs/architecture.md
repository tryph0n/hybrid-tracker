# Architecture

1. Each source module in `src/tracker/sources/` holds an adapter class. For an
   event source, `extract()` downloads the files of one open dataset, and
   `normalize()` maps the stored files to the unified schema.
2. `tracker ingest` saves the downloaded files in the raw store, validates the
   mapped events and stores them as a clean Parquet table in the raw store.
   No data file is committed to the repository.
3. `tracker build` writes the published tables from the clean tables, and
   `tracker publish` sends them to two public Hugging Face datasets.
4. The Streamlit page `src/streamlit_app.py` reads the published events from
   the public dataset, and falls back to its last good read or to a snapshot bundled in the image.
5. The pipeline refreshes the live sources every day and publishes the
   datasets and the app.

This page is generated from the code by `scripts/architecture.py`: do not edit
it by hand. After a change, run this command and commit the result:

```bash
uv run python scripts/architecture.py
```

The pipeline fails while the page is out of date.

## Overview

Where the events come from, where they are stored, and where they go. Rounded boxes are outside the repository. Edge labels name the pipeline job or the manual step that moves the data. The Docker image holds `src/`, `.streamlit/`, and the runtime packages of `uv.lock` (not the `browser`, `dev`, `docs` and `pipeline` groups).

```mermaid
flowchart TB
  source_eodi("eodi<br/>live")
  source_leiden("leiden<br/>static")
  source_eurepoc("eurepoc<br/>static")
  source_cedb("cedb<br/>live")
  source_stanford("stanford<br/>live")
  source_euvsdisinfo("euvsdisinfo<br/>live")
  ingest["tracker.pipeline.ingest"]
  app["streamlit_app.py"]
  service_Hugging_Face("Hugging Face")
  service_Heartbeat_monitor("Heartbeat monitor")
  service_Docker_Hub("Docker Hub")
  service_Render("Render")
  source_eodi -->|"Data job"| ingest
  source_leiden -->|"Data job"| ingest
  source_eurepoc -->|"Data job"| ingest
  source_cedb -->|"Data job"| ingest
  source_stanford -->|"Data job"| ingest
  source_euvsdisinfo -->|"Data job"| ingest
  ingest -->|"Hugging Face publish job"| service_Hugging_Face
  app -->|"Docker image job"| service_Docker_Hub
  service_Docker_Hub -->|"Deploy to Render job"| service_Render
  service_Hugging_Face -->|read by the app| app
```

| Source | Name | Kind | Licence | Clean table in the raw store |
| --- | --- | --- | --- | --- |
| `eodi` | [European Observatory of Drone Incidents](https://droneobservatory.eu) | live | CC BY 4.0 | `clean/eodi.parquet` |
| `leiden` | [Russian Operations Against Europe Dataset, 2022-2025](https://doi.org/10.7910/DVN/TQ0FMQ) | static | CC BY 4.0 | `clean/leiden.parquet` |
| `eurepoc` | [EuRepoC, Global Dataset of Cyber Incidents](https://doi.org/10.5281/zenodo.14965395) | static | CC BY-NC 4.0 | `clean/eurepoc.parquet` |
| `cedb` | [University of Maryland, Cyber Events Database](https://cybereventsdatabase.org) | live | Non-commercial use, by written permission of 2 December 2026 | `clean/cedb.parquet` |
| `stanford` | [Stanford GNSS interference](https://rfi.stanford.edu) | live | CC BY-NC 4.0 | `clean/stanford/` |
| `euvsdisinfo` | [EUvsDisinfo, Disinfo Database](https://euvsdisinfo.eu/) | live | Reuse authorised with acknowledgement of the source (EEAS legal notice) | `clean/euvsdisinfo/` |

## Pipeline

The jobs of each workflow in `.github/workflows/`. Jobs run from left to right: a job starts when the jobs it needs have passed. Dashed jobs run only when their `if` condition holds. Edge labels name the job outputs that the next job reads. Secrets and variables are set in the repository settings (Secrets and variables, Actions). The steps table leaves out the steps without a name, and shows "a script" for a `run` of several lines.

`ci.yml` runs on `pull_request`, `push` (`branches: main`), `workflow_call`.

```mermaid
flowchart LR
  classDef conditional stroke-dasharray: 6 4
  job_lint["Lint"]
  job_tests["Tests"]
  job_docs["Docs"]
  job_changelog["Changelog"]
  job_image_check["Docker build check"]
  job_lint --> job_docs
```

| Job | Runs if | Secrets and variables |
| --- | --- | --- |
| Lint |  |  |
| Tests |  |  |
| Docs |  |  |
| Changelog |  |  |
| Docker build check |  |  |

| Job | Step | Runs if | Runs |
| --- | --- | --- | --- |
| Lint | Install |  | `uv sync --locked` |
| Lint | Lint |  | `uv run ruff check . && uv run ruff format --check .` |
| Lint | Type check |  | `uv run --locked mypy` |
| Tests | Install |  | `uv sync --locked` |
| Tests | Check the app catalogue |  | `uv run python scripts/check_translations.py app` |
| Tests | Compile the app catalogues |  | `if compgen -G "src/tracker/locales/*/LC_MESSAGES/messages.po" > /dev/null; then uv run pybabel compile -d src/tracker/locales; fi` |
| Tests | Run the tests |  | `uv run pytest -n auto --cov --cov-report=term --cov-report=markdown-append:"$GITHUB_STEP_SUMMARY"` |
| Docs | Install |  | `uv sync --locked --group docs` |
| Docs | Check the architecture page |  | `uv run python scripts/architecture.py --check` |
| Docs | Build docs |  | `uv run sphinx-build -W --keep-going -b html docs docs/_build/html` |
| Docs | Check the Mermaid diagrams |  | a script |
| Changelog | Install |  | `uv sync --locked` |
| Changelog | Check the data entries and the commit links |  | `uv run python scripts/check_changelog.py` |
| Changelog | Check the draft of the history |  | `uv run pytest tests/test_changelog_draft.py::test_the_history_gives_the_eight_data_entries_once_each` |
| Docker build check | Build the image |  | `docker/build-push-action@c3c9e263c25d99ce0380d002d59b67737d91b0dc` |
| Docker build check | Check the user and the health check |  | a script |
| Docker build check | Start both containers |  | a script |
| Docker build check | Install the browser |  | a script |
| Docker build check | Wait for the health answer |  | a script |
| Docker build check | Wait for the Docker health status |  | `bash scripts/wait_for_container.sh health check "$CHECK_STARTED" 120` |
| Docker build check | Check that the container serves the country map files |  | a script |
| Docker build check | Check that the container serves the basemap style files |  | a script |
| Docker build check | Check that the container runs the entry with the warm-up |  | a script |
| Docker build check | Check that the container logs the Arrow memory pool as system |  | a script |
| Docker build check | Check that the warm-up reads the snapshot with no network |  | `bash scripts/wait_for_container.sh warmup offline "$OFFLINE_STARTED" 90` |
| Docker build check | Run the browser tests against the container |  | a script |
| Docker build check | Upload the screenshots | `${{ !cancelled() }}` | `actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9` |

`data.yml` runs on `workflow_dispatch` (`inputs: history: description: Fetch the Stanford history before the daily refresh, type: boolean, default: false, scheduled: description: Mark the daily run, started by the external scheduler at 04:17 UTC, type: boolean, default: false`).

```mermaid
flowchart LR
  classDef conditional stroke-dasharray: 6 4
  job_history["Stanford history"]:::conditional
  job_data["Data"]
  job_publish["Hugging Face publish"]:::conditional
  job_pages["GitHub Pages"]
  job_report_failure["Report failure"]:::conditional
  job_source_alerts["Source alerts"]:::conditional
  job_close_failure["Close failure issue"]:::conditional
  job_heartbeat["Heartbeat"]:::conditional
  job_data --> job_history
  job_data --> job_publish
  job_publish --> job_pages
  job_data --> job_report_failure
  job_publish --> job_report_failure
  job_pages --> job_report_failure
  job_source_alerts --> job_report_failure
  job_history --> job_report_failure
  job_data --> job_source_alerts
  job_data --> job_close_failure
  job_publish --> job_close_failure
  job_pages --> job_close_failure
  job_source_alerts --> job_close_failure
  job_history --> job_close_failure
  job_data --> job_heartbeat
  job_publish --> job_heartbeat
  job_source_alerts --> job_heartbeat
```

| Job | Runs if | Secrets and variables |
| --- | --- | --- |
| Stanford history | `inputs.history && github.ref == 'refs/heads/main'` |  |
| Data |  | `EUVSDISINFO_API_KEY` (secret), `EUVSDISINFO_API_URL` (secret) |
| Hugging Face publish | `github.ref == 'refs/heads/main'` |  |
| GitHub Pages |  |  |
| Report failure | `failure() \|\| (!cancelled() && contains(needs.*.result, 'cancelled'))` |  |
| Source alerts | `github.ref == 'refs/heads/main'` |  |
| Close failure issue | `${{ !failure() && !cancelled() && !contains(needs.*.result, 'cancelled') && inputs.scheduled }}` |  |
| Heartbeat | `${{ !failure() && !cancelled() && !contains(needs.*.result, 'cancelled') && inputs.scheduled }}` | `HEARTBEAT_URL` (secret) |

| Job | Step | Runs if | Runs |
| --- | --- | --- | --- |
| Stanford history | Install |  | `uv sync --locked` |
| Stanford history | Fetch the history |  | `uv run tracker history` |
| Data | Install |  | `uv sync --locked` |
| Data | Refresh live sources |  | `uv run tracker ingest live` |
| Data | Ingest static sources missing from the store |  | `uv run tracker ingest static --if-missing` |
| Data | Build the published tables |  | `uv run tracker build` |
| Data | Write the quality table and the run summary |  | `uv run tracker quality` |
| Data | Keep the published tables for the publish job |  | `actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9` |
| Hugging Face publish | Install |  | `uv sync --locked` |
| Hugging Face publish | Get the published tables |  | `actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333` |
| Hugging Face publish | Publish the open dataset |  | `uv run tracker publish open` |
| Hugging Face publish | Publish the NonCommercial dataset |  | `uv run tracker publish nc` |
| Report failure | Open an issue, or comment on the open one |  | a script |
| Source alerts | Install |  | `uv sync --locked` |
| Source alerts | Get the alerts of the quality check |  | `actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333` |
| Source alerts | Open, comment on or close the alert issues |  | `uv run tracker alerts --run-url "$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID"` |
| Close failure issue | Close the open failure issues |  | a script |
| Heartbeat | Ping the heartbeat monitor |  | a script |

`deploy.yml` runs on `push` (`branches: main, paths: Dockerfile, .dockerignore, README.md, pyproject.toml, uv.lock, .streamlit/**, src/**, .github/workflows/deploy.yml`).

```mermaid
flowchart LR
  classDef conditional stroke-dasharray: 6 4
  job_checks["Checks"]
  job_pages["GitHub Pages"]
  job_image["Docker image"]:::conditional
  job_deploy["Deploy to Render"]:::conditional
  job_checks --> job_pages
  job_checks --> job_image
  job_image -->|image| job_deploy
```

| Job | Runs if | Secrets and variables |
| --- | --- | --- |
| Checks |  |  |
| GitHub Pages |  |  |
| Docker image | `vars.DOCKER_IMAGE != ''` | `DOCKERHUB_TOKEN` (secret), `DOCKER_IMAGE` (variable) |
| Deploy to Render | `needs.image.outputs.image != ''` | `RENDER_DEPLOY_HOOK_URL` (secret) |

| Job | Step | Runs if | Runs |
| --- | --- | --- | --- |
| Docker image | Name the image and check the registry |  | a script |
| Docker image | Set up Buildx | `steps.image.outputs.published != 'true'` | `docker/setup-buildx-action@f87e5991a6d7451dcb8d9637bfbc97413f497069` |
| Docker image | Build the image for the scan | `steps.image.outputs.published != 'true'` | `docker/build-push-action@c3c9e263c25d99ce0380d002d59b67737d91b0dc` |
| Docker image | Scan the image and write the report | `steps.image.outputs.published != 'true'` | `aquasecurity/trivy-action@ed142fd0673e97e23eac54620cfb913e5ce36c25` |
| Docker image | Add the report to the job summary | `steps.image.outputs.published != 'true'` | a script |
| Docker image | Fail on a critical finding that has a fix | `steps.image.outputs.published != 'true'` | `aquasecurity/trivy-action@ed142fd0673e97e23eac54620cfb913e5ce36c25` |
| Docker image | Start the scanned image with no network | `steps.image.outputs.published != 'true'` | a script |
| Docker image | Log in to Docker Hub | `steps.image.outputs.published != 'true'` | `echo "$DOCKERHUB_TOKEN" \| docker login -u "${DOCKER_IMAGE%%/*}" --password-stdin` |
| Docker image | Publish the image with its provenance | `steps.image.outputs.published != 'true'` | `docker/build-push-action@c3c9e263c25d99ce0380d002d59b67737d91b0dc` |
| Docker image | Check that the pushed image is the scanned image | `steps.image.outputs.published != 'true'` | a script |
| Docker image | Attest the build provenance | `steps.image.outputs.published != 'true'` | `actions/attest@1e69f48acb82d1966a394da916b4c1698aa569d6` |
| Docker image | Move latest to the attested image | `steps.image.outputs.published != 'true'` | `docker buildx imagetools create --tag "$DOCKER_IMAGE:latest" "$DOCKER_IMAGE@$DIGEST"` |
| Deploy to Render | Deploy to Render |  | a script |
| Deploy to Render | Wait for the new image to answer | `steps.deploy.outputs.called == 'true'` | a script |
| Deploy to Render | Check the health path of the live app | `steps.deploy.outputs.called == 'true'` | a script |

`pages.yml` runs on `workflow_call`, `workflow_dispatch`.

```mermaid
flowchart LR
  classDef conditional stroke-dasharray: 6 4
  job_pages["GitHub Pages"]:::conditional
```

| Job | Runs if | Secrets and variables |
| --- | --- | --- |
| GitHub Pages | `github.ref == 'refs/heads/main'` |  |

| Job | Step | Runs if | Runs |
| --- | --- | --- | --- |
| GitHub Pages | Install without Streamlit |  | `uv sync --locked --no-install-package streamlit` |
| GitHub Pages | Compile the catalogues |  | `uv run --no-sync pybabel compile -d src/tracker/locales` |
| GitHub Pages | Build the site |  | `uv run --no-sync tracker site --out site` |
| GitHub Pages | Keep the site for the deploy |  | `actions/upload-pages-artifact@184611a949513b20f61dfa428290541c8711cfdf` |
| GitHub Pages | Deploy to GitHub Pages |  | `actions/deploy-pages@368f82528645a54fb793d4d04e342629a3f51346` |
| GitHub Pages | Check that both pages answer |  | a script |

## Modules

Python files and their imports: an arrow points to the imported module.

```mermaid
flowchart TB
  module_app_blocks["app.blocks"]
  module_app_cache["app.cache"]
  module_app_data_limits["app.data_limits"]
  module_app_datasets["app.datasets"]
  module_app_filter_query["app.filter_query"]
  module_app_footer["app.footer"]
  module_app_language["app.language"]
  module_app_navigation["app.navigation"]
  module_app_option_labels["app.option_labels"]
  module_app_overview["app.overview"]
  module_app_page_about["app.page_about"]
  module_app_page_actors["app.page_actors"]
  module_app_page_controls["app.page_controls"]
  module_app_page_countries["app.page_countries"]
  module_app_page_credits["app.page_credits"]
  module_app_page_data["app.page_data"]
  module_app_page_incidents["app.page_incidents"]
  module_app_page_map["app.page_map"]
  module_app_page_overview["app.page_overview"]
  module_app_page_privacy["app.page_privacy"]
  module_app_sidebar["app.sidebar"]
  module_app_source_records["app.source_records"]
  module_app_state["app.state"]
  module_app_warmup["app.warmup"]
  module_app_where["app.where"]
  module_start_py["start.py"]
  module_streamlit_app_py["streamlit_app.py"]
  module_tracker_addresses["tracker.addresses"]
  module_tracker_cli["tracker.cli"]
  module_tracker_clock["tracker.clock"]
  module_tracker_countries["tracker.countries"]
  module_tracker_display_actors["tracker.display.actors"]
  module_tracker_display_basemap["tracker.display.basemap"]
  module_tracker_display_basemap_files["tracker.display.basemap_files"]
  module_tracker_display_chart_tables["tracker.display.chart_tables"]
  module_tracker_display_charts["tracker.display.charts"]
  module_tracker_display_countries["tracker.display.countries"]
  module_tracker_display_country_map["tracker.display.country_map"]
  module_tracker_display_credits["tracker.display.credits"]
  module_tracker_display_design["tracker.display.design"]
  module_tracker_display_formats["tracker.display.formats"]
  module_tracker_display_gnss_look["tracker.display.gnss_look"]
  module_tracker_display_gnss_view["tracker.display.gnss_view"]
  module_tracker_display_hub["tracker.display.hub"]
  module_tracker_display_i18n["tracker.display.i18n"]
  module_tracker_display_labels["tracker.display.labels"]
  module_tracker_display_pages["tracker.display.pages"]
  module_tracker_display_privacy["tracker.display.privacy"]
  module_tracker_display_site["tracker.display.site"]
  module_tracker_display_site_charts["tracker.display.site_charts"]
  module_tracker_display_static_files["tracker.display.static_files"]
  module_tracker_display_steps["tracker.display.steps"]
  module_tracker_display_texts["tracker.display.texts"]
  module_tracker_display_views["tracker.display.views"]
  module_tracker_errors["tracker.errors"]
  module_tracker_gnss_cells["tracker.gnss_cells"]
  module_tracker_http["tracker.http"]
  module_tracker_layout["tracker.layout"]
  module_tracker_paths["tracker.paths"]
  module_tracker_periods["tracker.periods"]
  module_tracker_pipeline_alerts["tracker.pipeline.alerts"]
  module_tracker_pipeline_build["tracker.pipeline.build"]
  module_tracker_pipeline_card["tracker.pipeline.card"]
  module_tracker_pipeline_dedup["tracker.pipeline.dedup"]
  module_tracker_pipeline_gnss_layer["tracker.pipeline.gnss_layer"]
  module_tracker_pipeline_ingest["tracker.pipeline.ingest"]
  module_tracker_pipeline_publish["tracker.pipeline.publish"]
  module_tracker_pipeline_quality["tracker.pipeline.quality"]
  module_tracker_provenance["tracker.provenance"]
  module_tracker_records["tracker.records"]
  module_tracker_reference_actors["tracker.reference.actors"]
  module_tracker_reference_geonames["tracker.reference.geonames"]
  module_tracker_schema["tracker.schema"]
  module_tracker_sources["tracker.sources"]
  module_tracker_sources_base["tracker.sources.base"]
  module_tracker_sources_cedb["tracker.sources.cedb"]
  module_tracker_sources_eodi["tracker.sources.eodi"]
  module_tracker_sources_eurepoc["tracker.sources.eurepoc"]
  module_tracker_sources_euvsdisinfo["tracker.sources.euvsdisinfo"]
  module_tracker_sources_leiden["tracker.sources.leiden"]
  module_tracker_sources_stanford["tracker.sources.stanford"]
  module_tracker_store["tracker.store"]
  module_tracker_summary["tracker.summary"]
  module_tracker_text["tracker.text"]
  module_architecture_py["architecture.py"]
  module_check_changelog_py["check_changelog.py"]
  module_check_mermaid_py["check_mermaid.py"]
  module_check_translations_py["check_translations.py"]
  module_compare_layers_py["compare_layers.py"]
  module_cut_country_map_py["cut_country_map.py"]
  module_make_basemap_styles_py["make_basemap_styles.py"]
  module_make_country_outline_py["make_country_outline.py"]
  module_make_formats_py["make_formats.py"]
  module_make_gnss_cells_py["make_gnss_cells.py"]
  module_make_logo_py["make_logo.py"]
  module_make_preview_py["make_preview.py"]
  module_measure_load_py["measure_load.py"]
  module_app_blocks --> module_app_cache
  module_app_blocks --> module_app_filter_query
  module_app_blocks --> module_app_language
  module_app_blocks --> module_app_page_controls
  module_app_blocks --> module_app_state
  module_app_blocks --> module_tracker_display_actors
  module_app_blocks --> module_tracker_display_basemap
  module_app_blocks --> module_tracker_display_chart_tables
  module_app_blocks --> module_tracker_display_charts
  module_app_blocks --> module_tracker_display_design
  module_app_blocks --> module_tracker_display_formats
  module_app_blocks --> module_tracker_display_i18n
  module_app_blocks --> module_tracker_display_labels
  module_app_blocks --> module_tracker_display_pages
  module_app_blocks --> module_tracker_display_texts
  module_app_blocks --> module_tracker_display_views
  module_app_cache --> module_app_language
  module_app_cache --> module_tracker_clock
  module_app_cache --> module_tracker_display_actors
  module_app_cache --> module_tracker_display_charts
  module_app_cache --> module_tracker_display_hub
  module_app_cache --> module_tracker_display_i18n
  module_app_cache --> module_tracker_display_views
  module_app_cache --> module_tracker_sources
  module_app_data_limits --> module_app_blocks
  module_app_data_limits --> module_tracker_display_formats
  module_app_data_limits --> module_tracker_display_i18n
  module_app_data_limits --> module_tracker_display_labels
  module_app_data_limits --> module_tracker_schema
  module_app_data_limits --> module_tracker_sources
  module_app_datasets --> module_tracker_sources
  module_app_filter_query --> module_tracker_display_views
  module_app_filter_query --> module_tracker_schema
  module_app_footer --> module_app_blocks
  module_app_footer --> module_app_cache
  module_app_footer --> module_app_navigation
  module_app_footer --> module_app_page_about
  module_app_footer --> module_app_page_credits
  module_app_footer --> module_app_page_data
  module_app_footer --> module_app_page_privacy
  module_app_footer --> module_tracker
  module_app_footer --> module_tracker_display_hub
  module_app_footer --> module_tracker_display_pages
  module_app_footer --> module_tracker_display_texts
  module_app_footer --> module_tracker_sources
  module_app_language --> module_app_state
  module_app_language --> module_tracker_addresses
  module_app_language --> module_tracker_display_i18n
  module_app_navigation --> module_app_cache
  module_app_navigation --> module_app_page_about
  module_app_navigation --> module_app_page_actors
  module_app_navigation --> module_app_page_countries
  module_app_navigation --> module_app_page_credits
  module_app_navigation --> module_app_page_data
  module_app_navigation --> module_app_page_incidents
  module_app_navigation --> module_app_page_map
  module_app_navigation --> module_app_page_overview
  module_app_navigation --> module_app_page_privacy
  module_app_navigation --> module_tracker_display_texts
  module_app_overview --> module_app_blocks
  module_app_overview --> module_app_cache
  module_app_overview --> module_app_filter_query
  module_app_overview --> module_app_language
  module_app_overview --> module_app_page_controls
  module_app_overview --> module_tracker_display_charts
  module_app_overview --> module_tracker_display_countries
  module_app_overview --> module_tracker_display_i18n
  module_app_overview --> module_tracker_display_pages
  module_app_overview --> module_tracker_display_steps
  module_app_overview --> module_tracker_display_texts
  module_app_overview --> module_tracker_display_views
  module_app_page_about --> module_app_blocks
  module_app_page_about --> module_app_page_credits
  module_app_page_about --> module_tracker_display_i18n
  module_app_page_about --> module_tracker_display_pages
  module_app_page_about --> module_tracker_sources
  module_app_page_actors --> module_app_blocks
  module_app_page_actors --> module_app_cache
  module_app_page_actors --> module_app_filter_query
  module_app_page_actors --> module_app_language
  module_app_page_actors --> module_app_state
  module_app_page_actors --> module_tracker_display_actors
  module_app_page_actors --> module_tracker_display_chart_tables
  module_app_page_actors --> module_tracker_display_charts
  module_app_page_actors --> module_tracker_display_formats
  module_app_page_actors --> module_tracker_display_i18n
  module_app_page_actors --> module_tracker_display_labels
  module_app_page_actors --> module_tracker_display_pages
  module_app_page_actors --> module_tracker_display_texts
  module_app_page_actors --> module_tracker_display_views
  module_app_page_actors --> module_tracker_reference_actors
  module_app_page_actors --> module_tracker_sources
  module_app_page_controls --> module_app_filter_query
  module_app_page_controls --> module_app_state
  module_app_page_controls --> module_tracker_addresses
  module_app_page_controls --> module_tracker_display_pages
  module_app_page_controls --> module_tracker_display_views
  module_app_page_controls --> module_tracker_schema
  module_app_page_countries --> module_app_blocks
  module_app_page_countries --> module_app_cache
  module_app_page_countries --> module_app_filter_query
  module_app_page_countries --> module_app_option_labels
  module_app_page_countries --> module_app_overview
  module_app_page_countries --> module_app_page_controls
  module_app_page_countries --> module_app_sidebar
  module_app_page_countries --> module_app_state
  module_app_page_countries --> module_tracker_display_charts
  module_app_page_countries --> module_tracker_display_countries
  module_app_page_countries --> module_tracker_display_formats
  module_app_page_countries --> module_tracker_display_i18n
  module_app_page_countries --> module_tracker_display_labels
  module_app_page_countries --> module_tracker_display_pages
  module_app_page_countries --> module_tracker_display_texts
  module_app_page_countries --> module_tracker_display_views
  module_app_page_countries --> module_tracker_schema
  module_app_page_credits --> module_app_blocks
  module_app_page_credits --> module_app_cache
  module_app_page_credits --> module_tracker_display_credits
  module_app_page_credits --> module_tracker_display_formats
  module_app_page_credits --> module_tracker_display_i18n
  module_app_page_credits --> module_tracker_display_labels
  module_app_page_credits --> module_tracker_display_pages
  module_app_page_credits --> module_tracker_sources
  module_app_page_data --> module_app_blocks
  module_app_page_data --> module_app_cache
  module_app_page_data --> module_app_data_limits
  module_app_page_data --> module_app_datasets
  module_app_page_data --> module_app_page_credits
  module_app_page_data --> module_app_source_records
  module_app_page_data --> module_tracker_display_charts
  module_app_page_data --> module_tracker_display_formats
  module_app_page_data --> module_tracker_display_i18n
  module_app_page_data --> module_tracker_display_labels
  module_app_page_data --> module_tracker_display_pages
  module_app_page_data --> module_tracker_display_texts
  module_app_page_data --> module_tracker_display_views
  module_app_page_data --> module_tracker_schema
  module_app_page_data --> module_tracker_sources
  module_app_page_data --> module_tracker_sources_base
  module_app_page_incidents --> module_app_blocks
  module_app_page_incidents --> module_app_cache
  module_app_page_incidents --> module_app_page_controls
  module_app_page_incidents --> module_app_state
  module_app_page_incidents --> module_tracker_display_i18n
  module_app_page_incidents --> module_tracker_display_labels
  module_app_page_incidents --> module_tracker_display_pages
  module_app_page_incidents --> module_tracker_display_texts
  module_app_page_incidents --> module_tracker_display_views
  module_app_page_incidents --> module_tracker_schema
  module_app_page_incidents --> module_tracker_sources
  module_app_page_map --> module_app_blocks
  module_app_page_map --> module_app_cache
  module_app_page_map --> module_app_page_countries
  module_app_page_map --> module_app_page_incidents
  module_app_page_map --> module_app_state
  module_app_page_map --> module_app_where
  module_app_page_map --> module_tracker_display_gnss_view
  module_app_page_map --> module_tracker_display_i18n
  module_app_page_overview --> module_app_blocks
  module_app_page_overview --> module_app_cache
  module_app_page_overview --> module_app_overview
  module_app_page_overview --> module_app_page_actors
  module_app_page_overview --> module_app_page_countries
  module_app_page_overview --> module_app_page_incidents
  module_app_page_overview --> module_app_page_map
  module_app_page_overview --> module_app_state
  module_app_page_overview --> module_tracker_display_i18n
  module_app_page_overview --> module_tracker_display_pages
  module_app_page_overview --> module_tracker_display_texts
  module_app_page_privacy --> module_app_blocks
  module_app_page_privacy --> module_tracker_display_pages
  module_app_page_privacy --> module_tracker_display_privacy
  module_app_sidebar --> module_app_filter_query
  module_app_sidebar --> module_app_option_labels
  module_app_sidebar --> module_app_page_controls
  module_app_sidebar --> module_app_state
  module_app_sidebar --> module_tracker_display_i18n
  module_app_sidebar --> module_tracker_display_labels
  module_app_sidebar --> module_tracker_display_views
  module_app_sidebar --> module_tracker_periods
  module_app_sidebar --> module_tracker_schema
  module_app_source_records --> module_app_blocks
  module_app_source_records --> module_tracker_display_formats
  module_app_source_records --> module_tracker_display_i18n
  module_app_source_records --> module_tracker_display_views
  module_app_source_records --> module_tracker_schema
  module_app_state --> module_tracker_display_i18n
  module_app_state --> module_tracker_display_views
  module_app_warmup --> module_app_blocks
  module_app_warmup --> module_app_cache
  module_app_warmup --> module_app_language
  module_app_warmup --> module_app_overview
  module_app_warmup --> module_tracker_display_i18n
  module_app_warmup --> module_tracker_display_views
  module_app_where --> module_app_blocks
  module_app_where --> module_app_cache
  module_app_where --> module_app_language
  module_app_where --> module_tracker_display_charts
  module_app_where --> module_tracker_display_formats
  module_app_where --> module_tracker_display_gnss_view
  module_app_where --> module_tracker_display_i18n
  module_app_where --> module_tracker_display_steps
  module_app_where --> module_tracker_display_texts
  module_app_where --> module_tracker_display_views
  module_start_py --> module_app_warmup
  module_streamlit_app_py --> module_app_cache
  module_streamlit_app_py --> module_app_footer
  module_streamlit_app_py --> module_app_language
  module_streamlit_app_py --> module_app_navigation
  module_streamlit_app_py --> module_app_sidebar
  module_streamlit_app_py --> module_app_state
  module_streamlit_app_py --> module_tracker_display_design
  module_streamlit_app_py --> module_tracker_display_labels
  module_streamlit_app_py --> module_tracker_display_texts
  module_streamlit_app_py --> module_tracker_display_views
  module_streamlit_app_py --> module_tracker_paths
  module_tracker_cli --> module_tracker_display_hub
  module_tracker_cli --> module_tracker_display_site
  module_tracker_cli --> module_tracker_errors
  module_tracker_cli --> module_tracker_layout
  module_tracker_cli --> module_tracker_pipeline_alerts
  module_tracker_cli --> module_tracker_pipeline_build
  module_tracker_cli --> module_tracker_pipeline_ingest
  module_tracker_cli --> module_tracker_pipeline_publish
  module_tracker_cli --> module_tracker_pipeline_quality
  module_tracker_cli --> module_tracker_sources
  module_tracker_cli --> module_tracker_sources_stanford
  module_tracker_cli --> module_tracker_store
  module_tracker_cli --> module_tracker_summary
  module_tracker_display_actors --> module_tracker_display_labels
  module_tracker_display_actors --> module_tracker_display_views
  module_tracker_display_actors --> module_tracker_schema
  module_tracker_display_actors --> module_tracker_sources
  module_tracker_display_basemap --> module_tracker_display_basemap_files
  module_tracker_display_basemap --> module_tracker_display_i18n
  module_tracker_display_chart_tables --> module_tracker_display_i18n
  module_tracker_display_chart_tables --> module_tracker_display_labels
  module_tracker_display_chart_tables --> module_tracker_display_views
  module_tracker_display_charts --> module_tracker_display_chart_tables
  module_tracker_display_charts --> module_tracker_display_country_map
  module_tracker_display_charts --> module_tracker_display_formats
  module_tracker_display_charts --> module_tracker_display_gnss_look
  module_tracker_display_charts --> module_tracker_display_i18n
  module_tracker_display_charts --> module_tracker_display_labels
  module_tracker_display_charts --> module_tracker_display_views
  module_tracker_display_countries --> module_tracker_display_labels
  module_tracker_display_countries --> module_tracker_display_views
  module_tracker_display_countries --> module_tracker_schema
  module_tracker_display_credits --> module_tracker_display_i18n
  module_tracker_display_credits --> module_tracker_sources
  module_tracker_display_design --> module_tracker_display_charts
  module_tracker_display_design --> module_tracker_paths
  module_tracker_display_formats --> module_tracker_countries
  module_tracker_display_formats --> module_tracker_display_i18n
  module_tracker_display_gnss_view --> module_tracker_display_formats
  module_tracker_display_gnss_view --> module_tracker_display_gnss_look
  module_tracker_display_gnss_view --> module_tracker_display_i18n
  module_tracker_display_gnss_view --> module_tracker_gnss_cells
  module_tracker_display_gnss_view --> module_tracker_paths
  module_tracker_display_gnss_view --> module_tracker_periods
  module_tracker_display_gnss_view --> module_tracker_sources
  module_tracker_display_hub --> module_tracker_errors
  module_tracker_display_hub --> module_tracker_gnss_cells
  module_tracker_display_hub --> module_tracker_layout
  module_tracker_display_hub --> module_tracker_paths
  module_tracker_display_hub --> module_tracker_sources
  module_tracker_display_hub --> module_tracker_store
  module_tracker_display_labels --> module_tracker_display_formats
  module_tracker_display_labels --> module_tracker_display_i18n
  module_tracker_display_labels --> module_tracker_sources
  module_tracker_display_pages --> module_tracker_display_i18n
  module_tracker_display_privacy --> module_tracker_addresses
  module_tracker_display_privacy --> module_tracker_display_formats
  module_tracker_display_privacy --> module_tracker_display_i18n
  module_tracker_display_privacy --> module_tracker_display_pages
  module_tracker_display_site --> module_tracker_addresses
  module_tracker_display_site --> module_tracker_clock
  module_tracker_display_site --> module_tracker_display_chart_tables
  module_tracker_display_site --> module_tracker_display_charts
  module_tracker_display_site --> module_tracker_display_design
  module_tracker_display_site --> module_tracker_display_hub
  module_tracker_display_site --> module_tracker_display_i18n
  module_tracker_display_site --> module_tracker_display_labels
  module_tracker_display_site --> module_tracker_display_pages
  module_tracker_display_site --> module_tracker_display_privacy
  module_tracker_display_site --> module_tracker_display_site_charts
  module_tracker_display_site --> module_tracker_display_steps
  module_tracker_display_site --> module_tracker_display_texts
  module_tracker_display_site --> module_tracker_display_views
  module_tracker_display_site --> module_tracker_errors
  module_tracker_display_site --> module_tracker_paths
  module_tracker_display_site --> module_tracker_sources
  module_tracker_display_site_charts --> module_tracker_display_formats
  module_tracker_display_site_charts --> module_tracker_display_pages
  module_tracker_display_static_files --> module_tracker_errors
  module_tracker_display_steps --> module_tracker_display_basemap
  module_tracker_display_steps --> module_tracker_display_labels
  module_tracker_display_steps --> module_tracker_display_texts
  module_tracker_display_steps --> module_tracker_display_views
  module_tracker_display_texts --> module_tracker_display_formats
  module_tracker_display_texts --> module_tracker_display_i18n
  module_tracker_display_texts --> module_tracker_display_labels
  module_tracker_display_texts --> module_tracker_display_views
  module_tracker_display_texts --> module_tracker_schema
  module_tracker_display_views --> module_tracker_display_formats
  module_tracker_display_views --> module_tracker_display_i18n
  module_tracker_display_views --> module_tracker_display_labels
  module_tracker_display_views --> module_tracker_periods
  module_tracker_display_views --> module_tracker_schema
  module_tracker_display_views --> module_tracker_sources
  module_tracker_http --> module_tracker_errors
  module_tracker_pipeline_alerts --> module_tracker_errors
  module_tracker_pipeline_alerts --> module_tracker_sources
  module_tracker_pipeline_build --> module_tracker_errors
  module_tracker_pipeline_build --> module_tracker_layout
  module_tracker_pipeline_build --> module_tracker_paths
  module_tracker_pipeline_build --> module_tracker_pipeline_dedup
  module_tracker_pipeline_build --> module_tracker_pipeline_gnss_layer
  module_tracker_pipeline_build --> module_tracker_reference_actors
  module_tracker_pipeline_build --> module_tracker_reference_geonames
  module_tracker_pipeline_build --> module_tracker_schema
  module_tracker_pipeline_build --> module_tracker_sources
  module_tracker_pipeline_build --> module_tracker_sources_base
  module_tracker_pipeline_build --> module_tracker_sources_cedb
  module_tracker_pipeline_build --> module_tracker_sources_eurepoc
  module_tracker_pipeline_build --> module_tracker_sources_stanford
  module_tracker_pipeline_build --> module_tracker_store
  module_tracker_pipeline_build --> module_tracker_summary
  module_tracker_pipeline_card --> module_tracker_addresses
  module_tracker_pipeline_card --> module_tracker_errors
  module_tracker_pipeline_card --> module_tracker_layout
  module_tracker_pipeline_card --> module_tracker_paths
  module_tracker_pipeline_card --> module_tracker_reference_actors
  module_tracker_pipeline_card --> module_tracker_schema
  module_tracker_pipeline_card --> module_tracker_sources
  module_tracker_pipeline_card --> module_tracker_sources_euvsdisinfo
  module_tracker_pipeline_card --> module_tracker_sources_stanford
  module_tracker_pipeline_dedup --> module_tracker_countries
  module_tracker_pipeline_dedup --> module_tracker_errors
  module_tracker_pipeline_dedup --> module_tracker_schema
  module_tracker_pipeline_dedup --> module_tracker_text
  module_tracker_pipeline_gnss_layer --> module_tracker_clock
  module_tracker_pipeline_gnss_layer --> module_tracker_errors
  module_tracker_pipeline_gnss_layer --> module_tracker_gnss_cells
  module_tracker_pipeline_gnss_layer --> module_tracker_layout
  module_tracker_pipeline_gnss_layer --> module_tracker_periods
  module_tracker_pipeline_ingest --> module_tracker_errors
  module_tracker_pipeline_ingest --> module_tracker_layout
  module_tracker_pipeline_ingest --> module_tracker_records
  module_tracker_pipeline_ingest --> module_tracker_schema
  module_tracker_pipeline_ingest --> module_tracker_sources
  module_tracker_pipeline_ingest --> module_tracker_sources_base
  module_tracker_pipeline_ingest --> module_tracker_store
  module_tracker_pipeline_ingest --> module_tracker_summary
  module_tracker_pipeline_publish --> module_tracker_errors
  module_tracker_pipeline_publish --> module_tracker_layout
  module_tracker_pipeline_publish --> module_tracker_pipeline_card
  module_tracker_pipeline_publish --> module_tracker_provenance
  module_tracker_pipeline_publish --> module_tracker_schema
  module_tracker_pipeline_publish --> module_tracker_sources
  module_tracker_pipeline_publish --> module_tracker_store
  module_tracker_pipeline_publish --> module_tracker_summary
  module_tracker_pipeline_quality --> module_tracker_clock
  module_tracker_pipeline_quality --> module_tracker_errors
  module_tracker_pipeline_quality --> module_tracker_layout
  module_tracker_pipeline_quality --> module_tracker_records
  module_tracker_pipeline_quality --> module_tracker_schema
  module_tracker_pipeline_quality --> module_tracker_sources
  module_tracker_pipeline_quality --> module_tracker_sources_base
  module_tracker_pipeline_quality --> module_tracker_store
  module_tracker_pipeline_quality --> module_tracker_summary
  module_tracker_records --> module_tracker_clock
  module_tracker_records --> module_tracker_errors
  module_tracker_records --> module_tracker_layout
  module_tracker_records --> module_tracker_provenance
  module_tracker_records --> module_tracker_store
  module_tracker_reference_actors --> module_tracker_countries
  module_tracker_reference_actors --> module_tracker_errors
  module_tracker_reference_actors --> module_tracker_http
  module_tracker_reference_actors --> module_tracker_schema
  module_tracker_reference_actors --> module_tracker_store
  module_tracker_reference_geonames --> module_tracker_errors
  module_tracker_reference_geonames --> module_tracker_http
  module_tracker_reference_geonames --> module_tracker_store
  module_tracker_reference_geonames --> module_tracker_text
  module_tracker_schema --> module_tracker_errors
  module_tracker_sources --> module_tracker_reference_actors
  module_tracker_sources --> module_tracker_reference_geonames
  module_tracker_sources --> module_tracker_sources_base
  module_tracker_sources --> module_tracker_sources_cedb
  module_tracker_sources --> module_tracker_sources_eodi
  module_tracker_sources --> module_tracker_sources_eurepoc
  module_tracker_sources --> module_tracker_sources_euvsdisinfo
  module_tracker_sources --> module_tracker_sources_leiden
  module_tracker_sources --> module_tracker_sources_stanford
  module_tracker_sources --> module_tracker_store
  module_tracker_sources_base --> module_tracker_http
  module_tracker_sources_base --> module_tracker_layout
  module_tracker_sources_base --> module_tracker_store
  module_tracker_sources_cedb --> module_tracker_clock
  module_tracker_sources_cedb --> module_tracker_countries
  module_tracker_sources_cedb --> module_tracker_errors
  module_tracker_sources_cedb --> module_tracker_http
  module_tracker_sources_cedb --> module_tracker_paths
  module_tracker_sources_cedb --> module_tracker_reference_actors
  module_tracker_sources_cedb --> module_tracker_schema
  module_tracker_sources_cedb --> module_tracker_sources_base
  module_tracker_sources_cedb --> module_tracker_store
  module_tracker_sources_eodi --> module_tracker_clock
  module_tracker_sources_eodi --> module_tracker_errors
  module_tracker_sources_eodi --> module_tracker_schema
  module_tracker_sources_eodi --> module_tracker_sources_base
  module_tracker_sources_eodi --> module_tracker_store
  module_tracker_sources_eurepoc --> module_tracker_clock
  module_tracker_sources_eurepoc --> module_tracker_countries
  module_tracker_sources_eurepoc --> module_tracker_errors
  module_tracker_sources_eurepoc --> module_tracker_http
  module_tracker_sources_eurepoc --> module_tracker_reference_actors
  module_tracker_sources_eurepoc --> module_tracker_schema
  module_tracker_sources_eurepoc --> module_tracker_sources_base
  module_tracker_sources_eurepoc --> module_tracker_store
  module_tracker_sources_euvsdisinfo --> module_tracker_clock
  module_tracker_sources_euvsdisinfo --> module_tracker_countries
  module_tracker_sources_euvsdisinfo --> module_tracker_errors
  module_tracker_sources_euvsdisinfo --> module_tracker_http
  module_tracker_sources_euvsdisinfo --> module_tracker_layout
  module_tracker_sources_euvsdisinfo --> module_tracker_records
  module_tracker_sources_euvsdisinfo --> module_tracker_schema
  module_tracker_sources_euvsdisinfo --> module_tracker_sources_base
  module_tracker_sources_euvsdisinfo --> module_tracker_store
  module_tracker_sources_leiden --> module_tracker_clock
  module_tracker_sources_leiden --> module_tracker_countries
  module_tracker_sources_leiden --> module_tracker_errors
  module_tracker_sources_leiden --> module_tracker_http
  module_tracker_sources_leiden --> module_tracker_schema
  module_tracker_sources_leiden --> module_tracker_sources_base
  module_tracker_sources_leiden --> module_tracker_store
  module_tracker_sources_stanford --> module_tracker_clock
  module_tracker_sources_stanford --> module_tracker_errors
  module_tracker_sources_stanford --> module_tracker_http
  module_tracker_sources_stanford --> module_tracker_layout
  module_tracker_sources_stanford --> module_tracker_records
  module_tracker_sources_stanford --> module_tracker_sources_base
  module_tracker_sources_stanford --> module_tracker_store
  module_tracker_sources_stanford --> module_tracker_summary
  module_tracker_store --> module_tracker_clock
  module_tracker_store --> module_tracker_layout
  module_architecture_py --> module_tracker_layout
  module_architecture_py --> module_tracker_paths
  module_architecture_py --> module_tracker_sources
  module_check_changelog_py --> module_tracker_paths
  module_check_mermaid_py --> module_tracker_paths
  module_check_translations_py --> module_tracker_display_i18n
  module_check_translations_py --> module_tracker_paths
  module_cut_country_map_py --> module_tracker_display_country_map
  module_cut_country_map_py --> module_tracker_display_static_files
  module_cut_country_map_py --> module_tracker_http
  module_cut_country_map_py --> module_tracker_paths
  module_cut_country_map_py --> module_tracker_schema
  module_make_basemap_styles_py --> module_tracker_display_basemap_files
  module_make_basemap_styles_py --> module_tracker_display_i18n
  module_make_basemap_styles_py --> module_tracker_display_static_files
  module_make_basemap_styles_py --> module_tracker_http
  module_make_basemap_styles_py --> module_tracker_paths
  module_make_country_outline_py --> module_tracker_display_country_map
  module_make_country_outline_py --> module_tracker_display_static_files
  module_make_country_outline_py --> module_tracker_paths
  module_make_formats_py --> module_tracker_countries
  module_make_formats_py --> module_tracker_display_i18n
  module_make_formats_py --> module_tracker_paths
  module_make_gnss_cells_py --> module_tracker_display_static_files
  module_make_gnss_cells_py --> module_tracker_gnss_cells
  module_make_gnss_cells_py --> module_tracker_paths
  module_make_gnss_cells_py --> module_tracker_sources_stanford
  module_make_logo_py --> module_tracker_paths
  module_make_preview_py --> module_tracker_addresses
  module_make_preview_py --> module_tracker_display_design
  module_make_preview_py --> module_tracker_display_texts
  module_make_preview_py --> module_tracker_paths
  module_make_preview_py --> module_tracker_pipeline_card
  module_measure_load_py --> module_app_navigation
  module_measure_load_py --> module_tracker_paths
```

| Module | File | Purpose | Third-party imports |
| --- | --- | --- | --- |
| `app.blocks` | `src/app/blocks.py` | The blocks that the chart sections share. | pandas, streamlit |
| `app.cache` | `src/app/cache.py` | Cached functions of the page: one definition, so each page reads the same cache. | pandas, plotly, streamlit |
| `app.data_limits` | `src/app/data_limits.py` | The measured counts of the Data and method page, under the known limits. | pandas, streamlit |
| `app.datasets` | `src/app/datasets.py` | The links to the published datasets on the Hub. |  |
| `app.filter_query` | `src/app/filter_query.py` | The query string of the filters of the sidebar: which values the address carries. |  |
| `app.footer` | `src/app/footer.py` | The footer that the entry point draws after every page. | streamlit |
| `app.language` | `src/app/language.py` | The language of the session: its choice, its switch and the language of the page. | streamlit |
| `app.navigation` | `src/app/navigation.py` | The pages of the dashboard and their navigation. | streamlit |
| `app.option_labels` | `src/app/option_labels.py` | Keyed selectbox and multiselect that keep their value when the text of the value changes. | streamlit |
| `app.overview` | `src/app/overview.py` | The blocks of the Overview page: the headline figures, the place tiles, the latest incidents, the timeline, the domains, the countries affected and the states named. | pandas, plotly, streamlit |
| `app.page_about` | `src/app/page_about.py` | The About page: who maintains the project, the licences and how to contribute. | streamlit |
| `app.page_actors` | `src/app/page_actors.py` | The Actors page: the incidents linked to each state, and the groups that the sources name. | pandas, streamlit |
| `app.page_controls` | `src/app/page_controls.py` | The controls of the Incidents and Countries affected pages that the Reset filters button sets back. | streamlit |
| `app.page_countries` | `src/app/page_countries.py` | The Countries affected page: a ranking of the 43 states, then the figures of one country. | pandas, streamlit |
| `app.page_credits` | `src/app/page_credits.py` | The Credits page: who makes each dataset, where it comes from and how to credit it. | streamlit |
| `app.page_data` | `src/app/page_data.py` | The Data and method page: the sources, the definitions and the known limits. | pandas, streamlit |
| `app.page_incidents` | `src/app/page_incidents.py` | The Incidents page: the incident table, its search, the detail panel and downloads. | pandas, streamlit |
| `app.page_map` | `src/app/page_map.py` | The Geography page: the points map and the countries. | streamlit |
| `app.page_overview` | `src/app/page_overview.py` | The Overview page: the headline figures, the place tiles, the latest incidents, the timeline, the domains, the countries affected and the states named. | streamlit |
| `app.page_privacy` | `src/app/page_privacy.py` | The Data and privacy page: who receives which data of a visitor, why, for how long, and what the visitor can do. | streamlit |
| `app.sidebar` | `src/app/sidebar.py` | The filters of the sidebar. | pandas, streamlit |
| `app.source_records` | `src/app/source_records.py` | The table "What each source records" of the Data and method page. | pandas, streamlit |
| `app.state` | `src/app/state.py` | The view state: the one object that holds the page, the filters and the language. | streamlit |
| `app.warmup` | `src/app/warmup.py` | Fill the caches that the first visit of the default page reads, with no session. |  |
| `app.where` | `src/app/where.py` | The Where section and the countries section of the page. | pandas, streamlit |
| `start.py` | `src/start.py` | Entry of the image: serves the dashboard and warms the process in the background. | pyarrow, streamlit |
| `streamlit_app.py` | `src/streamlit_app.py` | Dashboard: maps and charts of the unified hybrid-incident dataset. | streamlit |
| `tracker.addresses` | `src/tracker/addresses.py` | Web addresses that the data run and the display layer both use. |  |
| `tracker.cli` | `src/tracker/cli.py` | The \`tracker\` command: one subcommand per action. |  |
| `tracker.clock` | `src/tracker/clock.py` | The current day, in UTC like the stored event dates. | pandas |
| `tracker.countries` | `src/tracker/countries.py` | The country rule of the tracker: which text is a country code, and the name of each. | pycountry |
| `tracker.display.actors` | `src/tracker/display/actors.py` | The counts of the Actors page and of the block of states on the Overview. | pandas |
| `tracker.display.basemap` | `src/tracker/display/basemap.py` | What the points map takes from its tile provider: the style file, the font and the credit. |  |
| `tracker.display.basemap_files` | `src/tracker/display/basemap_files.py` | The contract between the script that makes the basemap style files and the map. |  |
| `tracker.display.chart_tables` | `src/tracker/display/chart_tables.py` | The counts behind the charts and the tables that give the same counts as text. | pandas |
| `tracker.display.charts` | `src/tracker/display/charts.py` | Figures of the dashboard, as plain functions of data frames. | numpy, pandas, plotly |
| `tracker.display.countries` | `src/tracker/display/countries.py` | The ranking of the states of the European list by incidents. | pandas |
| `tracker.display.country_map` | `src/tracker/display/country_map.py` | The contract between the scripts of the countries map and the charts. |  |
| `tracker.display.credits` | `src/tracker/display/credits.py` | The credit entries of the Credits page, read from the registry. |  |
| `tracker.display.design` | `src/tracker/display/design.py` | The design values that the dashboard and the static front page share. |  |
| `tracker.display.formats` | `src/tracker/display/formats.py` | Numbers, dates and country names in the language of the page. |  |
| `tracker.display.gnss_look` | `src/tracker/display/gnss_look.py` | The levels, the mark and the look of the GNSS interference layer. | numpy |
| `tracker.display.gnss_view` | `src/tracker/display/gnss_view.py` | What the Geography page shows about the GNSS layer: the period, the legend and the warning. | pandas |
| `tracker.display.hub` | `src/tracker/display/hub.py` | Read the published tables from the public Hugging Face dataset. | huggingface_hub, pandas, pyarrow |
| `tracker.display.i18n` | `src/tracker/display/i18n.py` | The gettext function of the core and its lazy form. |  |
| `tracker.display.labels` | `src/tracker/display/labels.py` | Labels, colours, country names and source names of the dashboard. |  |
| `tracker.display.pages` | `src/tracker/display/pages.py` | The labels, the address paths and the storage key that the dashboard and the static front page share. |  |
| `tracker.display.privacy` | `src/tracker/display/privacy.py` | The "Data and privacy" text: who receives which data of a visitor, why, for how long, and what the visitor can do. |  |
| `tracker.display.site` | `src/tracker/display/site.py` | The static front page: one HTML page per language, built from the published tables. | pandas, plotly |
| `tracker.display.site_charts` | `src/tracker/display/site_charts.py` | The charts of the front page in both themes, the table under a chart, and the script that applies the theme of the page. | pandas, plotly |
| `tracker.display.static_files` | `src/tracker/display/static_files.py` | The hash, notice and write helpers that the scripts of \`src/static/\` files share. |  |
| `tracker.display.steps` | `src/tracker/display/steps.py` | The steps that turn the shown tables into the inputs of the timeline and the map. | pandas |
| `tracker.display.texts` | `src/tracker/display/texts.py` | Texts of the dashboard that the page shows beside its tables and charts. | pandas |
| `tracker.display.views` | `src/tracker/display/views.py` | Filters and headline counts of the dashboard, as plain functions on a frame. | numpy, pandas |
| `tracker.errors` | `src/tracker/errors.py` | Errors that the code raises on purpose with a message for the user. |  |
| `tracker.gnss_cells` | `src/tracker/gnss_cells.py` | The contract between the script that makes the GNSS cell shapes and its readers. |  |
| `tracker.http` | `src/tracker/http.py` | One HTTP GET and one User-Agent text for every source and reference dataset. |  |
| `tracker.layout` | `src/tracker/layout.py` | Paths in the raw store, the names of the published files, and the alerts file. |  |
| `tracker.paths` | `src/tracker/paths.py` | The folders of the repository, found from the path of this file. |  |
| `tracker.periods` | `src/tracker/periods.py` | The periods of the period filter, shared by the app and the data run. |  |
| `tracker.pipeline.alerts` | `src/tracker/pipeline/alerts.py` | One alert issue per source, kept open while the source has a cause. |  |
| `tracker.pipeline.build` | `src/tracker/pipeline/build.py` | Build the published tables from the clean tables of the raw store. | duckdb, pandas, pyarrow |
| `tracker.pipeline.card` | `src/tracker/pipeline/card.py` | Text of the dataset cards: licences, titles, intro, credits and the sections on the context tables. |  |
| `tracker.pipeline.dedup` | `src/tracker/pipeline/dedup.py` | Clusters of the rows that two sources record for one incident. | pandas, pycountry, rapidfuzz |
| `tracker.pipeline.gnss_layer` | `src/tracker/pipeline/gnss_layer.py` | The GNSS interference layer file: the share of each cell over each period. | pandas, pyarrow |
| `tracker.pipeline.ingest` | `src/tracker/pipeline/ingest.py` | Download sources, keep their payloads in the raw store and write clean tables. | pandas |
| `tracker.pipeline.publish` | `src/tracker/pipeline/publish.py` | Publish the tables of \`tracker build\` to the two public Hugging Face datasets. | huggingface_hub, pandas |
| `tracker.pipeline.quality` | `src/tracker/pipeline/quality.py` | Quality table and run summary: one row per source and per run. | pandas |
| `tracker.provenance` | `src/tracker/provenance.py` | Code commit and workflow run of a pipeline step, read from the GitHub variables. |  |
| `tracker.records` | `src/tracker/records.py` | Lineage and failure records of the sources, kept in the raw store. | pandas |
| `tracker.reference.actors` | `src/tracker/reference/actors.py` | Threat-group lookup from the MISP galaxy threat-actor cluster. | pandas |
| `tracker.reference.geonames` | `src/tracker/reference/geonames.py` | GeoNames populated places - reference data, not an event source. | pandas |
| `tracker.schema` | `src/tracker/schema.py` | Unified event schema shared by every source adapter. | pandas |
| `tracker.sources` | `src/tracker/sources/__init__.py` | Registry of data sources. |  |
| `tracker.sources.base` | `src/tracker/sources/base.py` | Base class of each kind of source. | pandas |
| `tracker.sources.cedb` | `src/tracker/sources/cedb.py` | University of Maryland, Cyber Events Database - live source. | pandas, pycountry |
| `tracker.sources.eodi` | `src/tracker/sources/eodi.py` | European Observatory of Drone Incidents (EODI) - live source. | pandas |
| `tracker.sources.eurepoc` | `src/tracker/sources/eurepoc.py` | EuRepoC, Global Dataset of Cyber Incidents - static source. | pandas |
| `tracker.sources.euvsdisinfo` | `src/tracker/sources/euvsdisinfo.py` | EUvsDisinfo: the \`cases\` tool of the provider's MCP server, and the reads. | pandas, pyarrow |
| `tracker.sources.leiden` | `src/tracker/sources/leiden.py` | Russian Operations Against Europe Dataset (Leiden University) - static source. | openpyxl, pandas |
| `tracker.sources.stanford` | `src/tracker/sources/stanford.py` | Stanford GNSS interference (rfi.stanford.edu): daily heatmaps and context table. | brotli, h3, pandas, pyarrow |
| `tracker.store` | `src/tracker/store.py` | Raw store client: keeps each source payload as fetched, with a manifest. | httpx2, huggingface_hub |
| `tracker.summary` | `src/tracker/summary.py` | The run summary: the Markdown file that a CI run shows on its page. |  |
| `tracker.text` | `src/tracker/text.py` | Text rules shared by the data run and the adapters. |  |
| `architecture.py` | `scripts/architecture.py` | Generate docs/architecture.md, the architecture diagrams, from the code. | yaml |
| `check_changelog.py` | `scripts/check_changelog.py` | Check that the changelog names each data version and links each entry to its commit. |  |
| `check_mermaid.py` | `scripts/check_mermaid.py` | Fail when a Mermaid diagram of the built docs has a syntax error. |  |
| `check_translations.py` | `scripts/check_translations.py` | Fail when the app catalogue does not follow the code. | babel |
| `compare_layers.py` | `scripts/compare_layers.py` | Fail when the pushed image does not hold the layers of the scanned image. |  |
| `cut_country_map.py` | `scripts/cut_country_map.py` | Cut the Natural Earth admin-0 countries file for the countries map. |  |
| `make_basemap_styles.py` | `scripts/make_basemap_styles.py` | Make the basemap style files of the points map. |  |
| `make_country_outline.py` | `scripts/make_country_outline.py` | Make the outline file that plotly.js fetches for the countries map. |  |
| `make_formats.py` | `scripts/make_formats.py` | Write the language files of the app from the Babel locale data. | babel, pycountry |
| `make_gnss_cells.py` | `scripts/make_gnss_cells.py` | Make the shapes of the H3 cells of the GNSS interference layer. | h3 |
| `make_logo.py` | `scripts/make_logo.py` | Draw the wordmark of the site as letter paths and write \`src/static/logo.svg\`. | fontTools |
| `make_preview.py` | `scripts/make_preview.py` | Draw the preview image of the static front page and write \`src/static/preview.png\`. | PIL, fontTools |
| `measure_load.py` | `scripts/measure_load.py` | Measure the load and interaction times of the dashboard in a limited process. | playwright |
