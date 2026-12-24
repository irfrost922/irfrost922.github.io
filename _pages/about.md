---
layout: default
title: about
permalink: /
nav: true
nav_order: 1
---

<link rel="stylesheet" href="/assets/portfolio.css" />

<section class="intro">
  <div>
    <p class="eyebrow">Experimental particle physics</p>
    <h1>Ian R. Frost</h1>
    <p class="lede">I study what goes missing in proton collisions.</p>
    <p>I’m an undergraduate studying physics and mathematics at the College of Alameda and an affiliate scientist at Lawrence Berkeley National Laboratory. With the ATLAS Collaboration at CERN, I look for signs of dark matter in collisions that produce a high-energy jet.</p>
    <div class="actions"><a class="primary" href="/projects/">Explore research <span aria-hidden="true">→</span></a><a href="/cv/">View CV</a></div>
  </div>
  <figure class="display">
    <a id="figure-link" href="/assets/img/boom.png"><img id="figure-img" src="/assets/img/boom.png" alt="Particle tracks radiating from a collision inside the ATLAS detector" width="1414" height="695" fetchpriority="high" /></a>
    <figcaption>
      <span aria-live="polite" id="figure-title">01 / 03 &nbsp; ATLAS event display</span>
      <span class="controls" hidden><button type="button" aria-label="Previous figure">←</button><button type="button" aria-label="Next figure">→</button></span>
    </figcaption>
  </figure>
</section>
<script src="/assets/figures.js" defer></script>

<section class="selections">
  <div class="sectionhead"><h2>Selected work</h2><a href="/projects/">All projects →</a></div>
  {% assign picks = site.projects | sort: "importance" %}
  {% for item in picks limit:3 %}
  <a class="study" href="{{ item.url }}"><span class="number">0{{ forloop.index }}</span><h3>{{ item.title }}</h3><span>{{ item.description }}</span><span class="arrow" aria-hidden="true">↗</span></a>
  {% endfor %}
</section>

<section class="note">
  <h2>Working in the open</h2>
  <div><p>I write Python notebooks for <a href="https://opendata.atlas.cern/">ATLAS Open Data</a>. You can start with a pair of muons, reconstruct the mass of the particle they came from, and compare your result with simulation.</p>
  <p>At Laney College, I founded a student research lab and the Society of Biologists and Chemists to help other community college students get hands-on research experience.</p>
  <p>For questions about my work, email <a href="mailto:irfrost@lbl.gov">irfrost@lbl.gov</a>.</p></div>
</section>
