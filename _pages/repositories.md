---
layout: default
title: code
permalink: /repositories/
nav: true
nav_order: 4
description: Python analysis scripts and ATLAS Open Data notebooks.
---

<link rel="stylesheet" href="/assets/portfolio.css" />

<p class="eyebrow">Research software</p>
<h1>Code</h1>

<div class="prose" markdown="1">

## MET trigger analysis

I use these Python scripts to compare trigger efficiency in collision data and simulation. They require ATLAS analysis files and the corresponding software environment. This repository contains the code only.

{% assign scripts = "https://github.com/irfrost922/irfrost922.github.io/blob/main/assets/scripts/" %}

1. [Scan a pilot sample]({{ scripts }}scan_met_trigger_mc_pilot.py) to check the Monte Carlo inputs.
2. Run the selection and record the cutflow for [collision data]({{ scripts }}run_met_trigger_period.py) or [Monte Carlo samples]({{ scripts }}run_met_trigger_mc_period.py).
3. [Combine the outputs and plot efficiency]({{ scripts }}plot_met_trigger_efficiency.py) as a function of missing transverse energy.

[Read about the monojet search](/projects/1_project/)

## Public notebooks

The [ATLAS Open Data notebook collection](https://github.com/atlas-outreach-data-tools/notebooks-collection-opendata/tree/main/13-TeV-examples/uproot_python) includes my work on [kinematics](/projects/7_project/) and [fake leptons](/projects/fake-leptons/). Both use public samples and Python.

## Portfolio source

I maintain this [Jekyll site on GitHub](https://github.com/irfrost922/irfrost922.github.io). You can also [browse my GitHub profile](https://github.com/irfrost922).

</div>
