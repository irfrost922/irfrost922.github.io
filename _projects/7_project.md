---
layout: default
title: Kinematics
permalink: /projects/7_project/
description: Reconstructing a Z boson from two muons and comparing collision data with simulation.
area: ATLAS Open Data
category: research
importance: 3
---

<link rel="stylesheet" href="/assets/portfolio.css" />

<p class="eyebrow"><a href="/projects/">Projects</a> &nbsp; / &nbsp; ATLAS Open Data</p>
<h1>Kinematics</h1>

<div class="prose" markdown="1">

A Z boson decays before it reaches the detector. Its decay products still carry enough information to estimate its mass. In this notebook, I use a pair of muons to show how that reconstruction works.

## Finding the peak

Each muon has a measured energy and three momentum components. Adding the two four-vectors gives the candidate’s total energy and momentum. Its invariant mass stays the same even when we switch reference frames.

<figure><img src="/assets/img/kinematics/invmass.png" alt="Normalized dimuon mass distribution with a peak near 91 GeV" /><figcaption>The blue outline shows ATLAS collision data, and the shaded distribution shows simulation. Both peak near the Z boson mass, marked in red.</figcaption></figure>

## Changing frames

The second part of the notebook applies a Lorentz boost to the muons. You can compare their motion in the detector frame with their motion in the rest frame of the pair, where their momenta point in opposite directions.

[Open the Kinematics notebook on GitHub ↗](https://github.com/atlas-outreach-data-tools/notebooks-collection-opendata/blob/main/13-TeV-examples/uproot_python/kinematics.ipynb)

[← All projects](/projects/)

</div>
