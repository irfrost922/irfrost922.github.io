---
layout: default
title: Missing Transverse Energy
permalink: /projects/2_project/
description: Separating the momentum carried by neutrinos from the effects of detector resolution.
area: ATLAS Open Data
category: research
importance: 2
---

<link rel="stylesheet" href="/assets/portfolio.css" />

<p class="eyebrow"><a href="/projects/">Projects</a> &nbsp; / &nbsp; ATLAS Open Data</p>
<h1>Missing Transverse Energy</h1>

<div class="prose" markdown="1">

Even a collision with no invisible particles can appear to have missing momentum. In this notebook I use simulated ATLAS Open Data samples to ask how much of the imbalance comes from measurement.

## Two ways to get an imbalance

The incoming protons travel along the beam line. In the plane perpendicular to it, the momenta of the particles produced in a collision should nearly balance. We estimate the missing momentum by adding the measured transverse momentum vectors and reversing the direction of the sum.

<figure><a href="/assets/img/met/recon.png"><img src="/assets/img/met/recon.png" alt="Distributions of reconstructed missing transverse energy in dimuon and WZ events" /></a><figcaption>The dimuon sample on the left peaks near zero. The WZ sample on the right has a longer tail, as expected when a neutrino can carry away momentum.</figcaption></figure>

## How precise is the estimate?

In simulation, I can compare the reconstructed momentum with the known momentum of invisible particles. The difference is a residual. Its center tells me about bias, and its spread tells me about resolution.

<figure><a href="/assets/img/met/3xresids.png"><img src="/assets/img/met/3xresids.png" alt="Three comparisons of reconstructed and true missing momentum using ATLAS Open Data" /></a><figcaption>Residual distributions from the notebook. Open the figure to inspect the axes and individual samples.</figcaption></figure>

Submitted to ATLAS Open Data with Zachary Marshall and Felix Meloni. [See the notebook list](/publications/).

[← All projects](/projects/)

</div>
