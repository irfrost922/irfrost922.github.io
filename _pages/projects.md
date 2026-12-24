---
layout: default
title: projects
permalink: /projects/
nav: true
nav_order: 2
description: Research, software and games by Ian R. Frost.
---

<link rel="stylesheet" href="/assets/portfolio.css" />

<h1>Projects</h1>

{% assign groups = "research,projects" | split: "," %}
{% assign studies = site.projects | sort: "importance" %}
{% for group in groups %}
<section class="project-group" id="{{ group }}">
  <h2>{{ group | capitalize }}</h2>
  <div class="catalog">
    {% for item in studies %}
    {% assign category = item.category | default: "projects" | downcase %}
    {% if category == group %}
    <a href="{{ item.url }}" class="entry">
      <span class="eyebrow">{{ item.area }}</span>
      <h3>{{ item.title }} <span aria-hidden="true">↗</span></h3>
      <p>{{ item.description }}</p>
    </a>
    {% endif %}
    {% endfor %}
  </div>
</section>
{% endfor %}
