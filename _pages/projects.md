---
layout: default
title: research
permalink: /projects/
nav: true
nav_order: 2
description: Physics analyses, open data and student research by Ian R. Frost.
---

<link rel="stylesheet" href="/assets/portfolio.css" />

<p class="eyebrow">Projects</p>
<h1>Research</h1>

<div class="catalog">
{% assign studies = site.projects | sort: "importance" %}
{% for item in studies %}
<a href="{{ item.url }}" class="entry">
  <span class="eyebrow">{{ item.area }}</span>
  <h2>{{ item.title }} <span aria-hidden="true">↗</span></h2>
  <p>{{ item.description }}</p>
</a>
{% endfor %}
</div>
