# SPDX-FileCopyrightText: 2026 Stefano Campanella
# SPDX-License-Identifier: MIT
"""Every recipe loads with the models of the pinned arco-make, as its commands read it: unknown
keys, unknown steps and wrong arguments fail here, not at the start of a download (no data are
read)."""

import datetime
import pathlib
import re
import tomllib

import numpy as np
import pytest
import xarray as xr
from arcomake.cli_utils import read_configs
from arcomake.download import DownloadConfig
from arcomake.processing_utils import regrid
from arcomake.validate import ValidateConfig

CONFIGS = pathlib.Path(__file__).parents[2] / "configs"
# The model of each recipe folder: the command that reads its recipes.
SCHEMAS = {"download": DownloadConfig, "validate": ValidateConfig}
RECIPES = sorted(CONFIGS.rglob("*.toml"))


def test_every_folder_has_a_model():
  """A recipe in a folder without a model would go unchecked."""
  assert RECIPES
  assert {path.parent.name for path in RECIPES} <= set(SCHEMAS)


@pytest.mark.parametrize("path", RECIPES, ids=lambda path: str(path.relative_to(CONFIGS)))
def test_the_recipe_loads(path: pathlib.Path):
  read_configs(str(path), schema=SCHEMAS[path.parent.name])


DOWNLOADS = sorted((CONFIGS / "download").glob("*.toml"))
ROOT = CONFIGS.parent


def _forecast_sh_default(name: str) -> str:
  """The default of one of scripts/forecast.sh's settings (`NAME=value` at the top)."""
  text = (ROOT / "scripts" / "forecast.sh").read_text()
  match = re.search(rf'^{name}="?([^"\n]+)"?$', text, re.MULTILINE)
  assert match, name
  return match.group(1)


def _collection_timeout() -> datetime.timedelta:
  text = (ROOT / "systemd" / "arco-ocean-forecast.service").read_text()
  match = re.search(r"^TimeoutStartSec=(\d+)h$", text, re.MULTILINE)
  assert match
  return datetime.timedelta(hours=int(match.group(1)))


@pytest.mark.parametrize("path", DOWNLOADS, ids=lambda path: path.name)
def test_a_download_outlasts_an_outage(path: pathlib.Path):
  """Each download recipe gives its [retries] (arco-make's default may change). A historical
  block waits out an hour of outage of a source (scripts/download.sh then resumes the run). A
  forecast run's waits, times scripts/forecast.sh's attempts, outlast hours for each resolution;
  for all of them, they leave a third of the collection unit's time for the attempts."""
  assert "retries" in tomllib.loads(path.read_text()), "the recipe gives no [retries]"
  config = read_configs(str(path), schema=DownloadConfig)
  waited = sum(config.retries.waits(), datetime.timedelta())
  if config.forecast is None:
    assert waited >= datetime.timedelta(hours=1)
    return
  attempts = int(_forecast_sh_default("ATTEMPTS"))
  delay = datetime.timedelta(seconds=int(_forecast_sh_default("RETRY_DELAY")))
  resolutions = len(_forecast_sh_default("RESOLUTIONS").split(","))
  per_resolution = attempts * waited + (attempts - 1) * delay
  assert per_resolution >= datetime.timedelta(hours=2)
  assert resolutions * per_resolution <= 2 / 3 * _collection_timeout()


FORECASTS = [path for path in DOWNLOADS if path.name.startswith("forecast_")]


@pytest.mark.parametrize("dataset", ["ifs", "ifs_cumulative"])
@pytest.mark.parametrize("path", FORECASTS, ids=lambda path: path.name)
def test_ifs_is_regridded_up_to_the_poles(path: pathlib.Path, dataset: str):
  """The regrid step of the IFS fields keeps a constant on the whole target grid: on the grid of
  its source (0.25 degrees), the conservative method leaves the polar rows missing, or 0."""
  recipe = tomllib.loads(path.read_text())
  (step,) = (s for s in recipe["datasets"][dataset]["postprocess"] if s["name"] == "regrid")
  arguments = {key: value for key, value in step.items() if key not in ("name", "grid")}
  source = xr.Dataset(
    {"field": (("latitude", "longitude"), np.full((721, 1440), 300.0, "float32"))},
    {"latitude": np.linspace(-90, 90, 721), "longitude": np.arange(-180, 180, 0.25)},
  )
  target = regrid(source, recipe["grids"][step["grid"]], **arguments)
  np.testing.assert_allclose(target["field"], 300.0, rtol=1e-6)
  assert target["longitude"].values[0] == 0 and target["longitude"].values[-1] < 360
