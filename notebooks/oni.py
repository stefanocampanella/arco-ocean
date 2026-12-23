# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %%
# SPDX-FileCopyrightText: 2023 ClimateMatchAcademy
# SPDX-FileCopyrightText: 2026 Stefano Campanella
# SPDX-License-Identifier: CC-BY-4.0 AND BSD-3-Clause
# Adapted from Climatematch's tutorial (text under CC BY 4.0, code under the BSD 3-Clause License).
# /// script
# requires-python = ">=3.13"
# dependencies = [
#     "cartopy",
#     "icechunk>=2",
#     "matplotlib",
#     "numpy",
#     "xarray",
#     "zarr",
# ]
# ///
import cartopy.crs as ccrs
import icechunk
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr
import zarr

# %% [markdown]
# # Computing the Oceanic Niño Index (ONI) with Xarray and ARCO-OCEAN
#
# This notebook has been adapted from another by [Climatematch](https://comptools.climatematch.io/), you can find the original [here](https://comptools.climatematch.io/tutorials/W1D2_Ocean-AtmosphereReanalysis/student/W1D2_Tutorial1.html#video-1-el-nino-southern-oscillation). All credit for the original content goes to the authors.
#
# Climatematch credit: Abigail Bodner, Momme Hell, Aurora Basinski, Yosemley Bermúdez, Katrina Dobson, Danika Gupta, Maria Gonzalez, Will Gregory, Nahid Hasan, Paul Heubel, Sherry Mi, Beatriz Cosenza Muralles, Jenna Pearson, Chi Zhang, Ohad Zivan, Paul Heubel, Jenna Pearson, Chi Zhang, Ohad Zivan, Wesley Banfield, Paul Heubel, Jenna Pearson, Konstantine Tsafatinos, Chi Zhang, Ohad Zivan
#
# ## Tutorial objectives
#
# In this notebook, you will practice using Xarray to examine sea surface temperature (SST) from the [ARCO-OCEAN dataset](https://github.com/stefanocampanella/arco-ocean), and explore variations in the climate system that occur during El Niño and La Niña events. You will learn to:
#
# 1. Open the ARCO-OCEAN dataset on the cloud and select data using `.sel()`.
# 2. Compute a monthly climatology and its anomalies using `.resample()` and `.groupby()`.
# 3. Use `.rolling()` to compute a moving average.
# 4. Compute and plot the Oceanic Niño Index.
#
# After completing the tasks above, you should be able to plot the [Oceanic Niño Index](https://climatedataguide.ucar.edu/climate-data/nino-sst-indices-nino-12-3-34-4-oni-and-tni) that looks similar to the figure below. The red and blue regions correspond to the phases of El Niño and La Niña, respectively.
#
# ![ONI index plot from NCAR Climate Data Guide](https://climatedataguide.ucar.edu/sites/default/files/styles/extra_large/public/2022-03/indices_oni_2_2_lg.png)
#
# Credit: [NCAR](https://climatedataguide.ucar.edu/sites/default/files/styles/extra_large/public/2022-03/indices_oni_2_2_lg.png)

# %% [markdown]
# ## Introduction to El Niño Southern Oscillation (ENSO)
#
# The geographic region between **5ºN-5ºS and 190ºE-240ºE (or 170ºW-120ºW)**, known as the **Niño 3.4 region**, is in the tropical Pacific Ocean and is commonly used as a metric for determining the phase of the El Niño-Southern Oscillation (ENSO). ENSO is a recurring climate pattern involving changes in sea surface temperature (SST) in the central and eastern tropical Pacific Ocean, which has two alternating phases:
#
# - **El Niño:** the phase of ENSO characterized by warmer than average SSTs in the central and eastern tropical Pacific Ocean, weakened east-to-west equatorial winds, and increased rainfall in the eastern tropical Pacific.
# - **La Niña:** the phase of ENSO which is characterized by cooler than average SSTs in the central and eastern tropical Pacific Ocean, stronger east-to-west equatorial winds, and decreased rainfall in the eastern tropical Pacific.
#
# This Niño 3.4 region is the most representative of the ENSO phenomenon (cf. [Barnston et al. 1997](https://doi.org/10.1080/07055900.1997.9649597)) and therefore state-of-the-art. Regions 1 to 4 have been historical choices however are still used for historical comparisons and to investigate certain features of the [multifaceted ENSO](https://www.climate.gov/news-features/blogs/enso/why-are-there-so-many-enso-indexes-instead-just-one).

# %% [markdown]
# ## Calculate the Oceanic Niño Index
#
# To calculate the [Oceanic Niño Index](https://climatedataguide.ucar.edu/climate-data/nino-sst-indices-nino-12-3-34-4-oni-and-tni) (ONI) you will:
#
# 1.  Select SST data from the Niño 3.4 region of 5ºN - 5ºS and 190ºE - 240ºE (or 170ºW - 120ºW), mapped with the other Niño regions on [NOAA NCEI's ENSO page](https://www.ncei.noaa.gov/access/monitoring/enso/sst).
# 2.  Compute the monthly climatology of the region, that is, the mean of all Januaries, of all Februaries, and so on.
# 3.  Subtract it from the monthly means to obtain the anomalies, and average them over the region, weighted by area, to obtain a time series.
# 4.  Smooth the time series with a 3-month running mean.

# %% [markdown]
# ## Open the SST data
#
# ARCO-OCEAN is stored on AWS S3 as an [Icechunk](https://icechunk.io) repository per resolution, readable without credentials ([Data access](https://stefanocampanella.github.io/arco-ocean/access/)). We use the daily dataset at 1°. Opening it is quick, as no data are read until their values are needed.

# %%
zarr.config.set({"async.concurrency": 64})  # download up to 64 chunks at a time

storage = icechunk.s3_storage(
  bucket="ogs-arco-ocean", prefix="historical/res=1p0", region="eu-south-1", anonymous=True
)
session = icechunk.Repository.open(storage).readonly_session("main")
arco_ocean = xr.open_zarr(session.store, consolidated=False, chunks=None)
arco_ocean

# %% [markdown]
# The sea surface temperature is the temperature (`thetao`) at the first depth level, about 0.5 m.

# %%
sst = arco_ocean["thetao"].isel(depth=0, drop=True)
sst


# %%
def plot(da: xr.DataArray, vmin=-2, vmax=30, extent=None, **kwargs):
  # create a figure
  plt.figure()

  # assign axis and define the projection, centred in the Pacific
  ax = plt.axes(projection=ccrs.Robinson(central_longitude=180))

  # add gridlines (lon and lat)
  ax.gridlines()

  if extent is not None:
    ax.set_extent(extent)

  da.plot(
    ax=ax,
    transform=ccrs.PlateCarree(),  # the coordinates of our data are longitudes and latitudes
    vmin=vmin,
    vmax=vmax,  # define the temp range of the colorbar from -2 to 30C
    cmap="coolwarm",  # choose a colormap
    cbar_kwargs={"location": "bottom"},
    **kwargs,
  )


# %%
plot(sst.sel(time="2015-12-15"))

# %% [markdown]
# ## Select the Niño 3.4 region
#
# You may have noticed that the `lon` for the SST data is organized between 0°–360°E.

# %%
sst.lon

# %% [markdown]
# This differs from how we typically use `longitude` (-180° to 180°). How do we convert the value of longitude between two systems (0° to 360° v.s. -180° to 180°)?
#
# Let's use `lon2` to refer to the longitude system of 0° to 360° while `lon` refers to the system of -180° to 180°.
#
# Note that 0° to 360° is equivalent to 0° to 180°, -180° to 0°.
# In other words, `lon2 = 181°` is the same as `lon = -179°`. Hence, in the western hemisphere, `lon2 = lon + 360`.
#
# Therefore, the Niño 3.4 region should be (-5° to 5°, 190° to 240°) using the `lon2` system.
#
# Now that we have identified the longitude values we need to select, we will select the Niño 3.4 region using the [`.sel()`](https://docs.xarray.dev/en/latest/generated/xarray.Dataset.sel.html) method, and read its whole series into memory. The data are stored in one piece per day, which is read whole even for a small region: it takes about a minute, depending on the network.

# %%
# select just the Niño 3.4 region (note our longitude values are in degrees east) by slicing
nino34 = sst.sel(lat=slice(-5, 5), lon=slice(190, 240)).load()
nino34

# %% [markdown]
# Let's utilize the same code we used to plot the entire Earth, but this time focusing on the Niño 3.4 region slice only.

# %%
plot(nino34.sel(time="2015-12-15"), extent=(120, 300, 10, -10))

# %% [markdown]
# ## Compute the climatology and the anomalies
#
# The dataset is daily: first we average each month. The **climatology** is then the mean of each of the twelve months of the year over a reference period, here the 30 years from 1993 to 2022, and the **anomaly** is the difference between a month and the climatology of that month of the year.
#
# The two have different time dimensions, the months of the record and the twelve months of the year. `.groupby("time.month")` matches them: the subtraction below takes from every January the mean January, and so on.

# %%
monthly = nino34.resample(time="MS").mean()
climatology = monthly.sel(time=slice("1993", "2022")).groupby("time.month").mean()
anomaly = monthly.groupby("time.month") - climatology
anomaly

# %% [markdown]
# ## Compute the area average of the anomaly
#
# The cells of a regular grid get smaller towards the poles, in proportion to the cosine of the latitude, so each one is weighted by its area. The averages of the anomalies over the region give a time series with a temporal resolution of months.

# %%
area_weights = np.cos(np.deg2rad(anomaly.lat))
oni = anomaly.weighted(area_weights).mean(dim=["lat", "lon"])
oni

# %% [markdown]
# ## Smooth the anomaly time series
#
# ENSO occurs on interannual timescales (a few years or more). To isolate the variability of this longer-term phenomenon on the Niño 3.4 region, we can smooth out the fluctuations due to variability on shorter timescales. To achieve this, we will apply a 3-month running mean to our time series of SST anomalies.
#
# In other words, even though we have almost the same amount of values in our time series, one SST anomaly entry now also depends on its neighboring months. The neighboring entries now influence the extremity of, e.g., a peak, by reducing its height in correspondence with their difference to this fluctuation. In summary, this removes short-term deviations and highlights when the signal is sustained over a longer time.

# %%
# smooth using a centered 3 month running mean
oni_smoothed = oni.rolling(time=3, center=True).mean()

# %%
plt.figure()
ax = plt.axes()

# plot the monthly data and the smoothed data on the assigned axis
oni.plot(ax=ax)
oni_smoothed.plot(ax=ax)

ax.legend(["monthly", "3-month running mean"])
ax.set_ylabel("Sea Surface Temperature Anomalies (°C)")
ax.set_xlabel("Time (years)")

# %% [markdown]
# ## Plot the time series and identify El Niño and La Niña events
#
# We will highlight values in excess of $\pm$0.5, roughly corresponding to El Niño (warm) and La Niña (cold) events.

# %%
plt.figure()

plt.fill_between(  # plot with color in between
  oni_smoothed.time.data,  # x values
  # top boundary - y values above or equal 0.5
  oni_smoothed.where(oni_smoothed >= 0.5).data,
  0.5,  # bottom boundary - 0.5
  color="red",  # color
  alpha=0.9,  # transparency value
)
plt.fill_between(
  oni_smoothed.time.data,
  oni_smoothed.where(oni_smoothed <= -0.5).data,
  -0.5,
  color="blue",
  alpha=0.9,
)

oni_smoothed.plot(color="black")  # plot the smoothed data
plt.axhline(0, color="black", lw=0.5)  # add a black line at x=0
plt.axhline(0.5, color="black", linewidth=0.5, linestyle="dotted")  # and at x = 0.5
plt.axhline(-0.5, color="black", linewidth=0.5, linestyle="dotted")  # and at x = -0.5

# aesthetics
plt.title("Oceanic Niño Index (ONI)")
plt.xlabel("Time (years)")
plt.ylabel("Sea Surface Temperature Anomalies (°C)")

# %% [markdown]
# The strongest events of the record stand out: the El Niños of 1997-98, 2015-16 and 2023-24, and the La Niñas of 1999-2000 and 2010-11. Their dates and peaks:

# %%
for years in (("1997", "1998"), ("2015", "2016"), ("2023", "2024")):
  peak = oni_smoothed.sel(time=slice(*years)).idxmax()
  print(f"{peak.dt.strftime('%B %Y').item()}: {oni_smoothed.sel(time=peak).item():+.2f} °C")
