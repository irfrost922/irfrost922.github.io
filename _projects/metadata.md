---
layout: default
title: Open Data Metadata
permalink: /projects/metadata/
description: Making simulation samples easier to identify by checking descriptions, generation settings and links.
area: ATLAS Open Data
category: research
importance: 5
---

<link rel="stylesheet" href="/assets/portfolio.css" />

<p class="eyebrow"><a href="/projects/">Projects</a> &nbsp; / &nbsp; ATLAS Open Data</p>
<h1>Open Data Metadata</h1>

<div class="prose" markdown="1">

Before I can compare a simulated sample with collision data, I need to know what process the sample represents and how it was generated. A broken link or an incomplete description makes that difficult, even if the underlying data are intact.

## Checking the catalog

I wrote Python tools to review ATLAS Open Data metadata in batches. I compared dataset descriptions, generator settings and references to the records they pointed to. I used structured JSON patches to separate individual proposed corrections from the original records.

## JSON Patch Mass Editor

I built a Python desktop editor to prepare the same correction across multiple datasets. It scans a JSON file for dataset IDs and keeps track of each record’s full path. I can select a range of IDs, queue edits, and preview the individual operations before exporting a separate JSON Patch file.

[View JSON Patch Mass Editor v8 on GitHub ↗](https://github.com/irfrost922/irfrost922.github.io/blob/main/assets/scripts/json_patch_mass_editor_v8.pyw)

To run it locally, download the [Python script](https://raw.githubusercontent.com/irfrost922/irfrost922.github.io/main/assets/scripts/json_patch_mass_editor_v8.pyw) and open it with Python 3 and Tkinter installed.

## Reviewing the changes

I checked the patches against the available datasets and flagged ambiguous entries for review. That distinction matters when a proposed change looks consistent with neighboring entries but the underlying dataset is unavailable.

[Explore ATLAS Open Data ↗](https://opendata.atlas.cern/)

[← All projects](/projects/)

</div>
