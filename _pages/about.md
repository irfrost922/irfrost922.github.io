---
layout: default
title: about
permalink: /
---

<link rel="stylesheet" href="/assets/portfolio.css" />

<section class="intro">
  <div>
    <p class="eyebrow">Experimental particle physics</p>
    <h1>Ian R. Frost</h1>
    <p class="lede">Lawrence Berkeley National Laboratory · ATLAS Collaboration · College of Alameda</p>
    <p>I study physics and mathematics at the College of Alameda and work as an affiliate scientist at Berkeley Lab. I search for signs of dark matter in ATLAS collisions by studying events with a high-energy jet and an imbalance in transverse momentum.</p>
    <div class="actions"><a class="primary" href="/projects/">Explore projects <span aria-hidden="true">→</span></a><a href="/cv/">View CV</a></div>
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
  <div>
    <p>Through <a href="https://opendata.atlas.cern/">ATLAS Open Data</a>, we make collision data public and open-source the code we use to analyze it. Students can work with real measurements from the Large Hadron Collider without having to join a research group first.</p>
    <p>To make advanced high-energy physics easier to learn, we pair each step in our <a href="/publications/">Python notebooks</a> with the reasoning behind it. Students can reproduce a result, change which events they select, and see how that choice affects the comparison between data and simulation.</p>
  </div>
</section>
