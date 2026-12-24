---
layout: default
title: Fake Leptons
permalink: /projects/fake-leptons/
description: Investigating why a detector can reconstruct a different number of leptons than a decay produces.
area: ATLAS Open Data
category: research
importance: 4
---

<link rel="stylesheet" href="/assets/portfolio.css" />

<p class="eyebrow"><a href="/projects/">Projects</a> &nbsp; / &nbsp; ATLAS Open Data</p>
<h1>Fake Leptons</h1>

<div class="prose" markdown="1">

Counting electrons and muons seems straightforward until the detector misses a particle or identifies a different particle as a lepton. In this notebook I explore those possibilities using simulated events.

## Counting reconstructed leptons

<figure><img src="/assets/img/fake/recon.png" alt="Lepton counts from zero through four in simulated top quark pair events" /><figcaption>In this sample, 446,233 events have no reconstructed lepton above 20 GeV. The count depends on the selection, including the momentum threshold.</figcaption></figure>

## When a photon converts

A photon can interact with detector material and produce an electron–positron pair. I compare two-photon candidates with electron–photon candidates to look for a signature of this process.

<figure><img src="/assets/img/fake/photon.png" alt="Two mass peaks around 125 GeV in simulated Higgs decays" /><figcaption>Both candidate types peak near the same mass. The electron–photon candidates in orange are much less frequent. The vertical scale is logarithmic.</figcaption></figure>

[Open the Fake Leptons notebook on GitHub ↗](https://github.com/atlas-outreach-data-tools/notebooks-collection-opendata/blob/main/13-TeV-examples/uproot_python/fakeleptons.ipynb)

[← All projects](/projects/)

</div>
