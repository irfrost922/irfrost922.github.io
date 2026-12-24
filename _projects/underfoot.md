---
layout: default
title: Underfoot
permalink: /projects/underfoot/
description: A 3D real-time strategy game about building and defending a black garden ant colony.
area: Game development
category: projects
importance: 7
---

<link rel="stylesheet" href="/assets/portfolio.css" />

<p class="eyebrow"><a href="/projects/#projects">Projects</a> &nbsp; / &nbsp; Game development</p>
<h1>Underfoot</h1>

<div class="prose" markdown="1">

Underfoot is a single-player strategy game I’m developing for the browser. You lead a colony of black garden ants in a backyard shared with rival colonies. Above ground, you lay pheromone trails to guide workers toward food. Below ground, you decide how to spend what they bring back.

<a class="primary" href="https://github.sickofmeaning.com/games/underfoot/Underfoot.html">Play Underfoot ↗</a>

Use a desktop browser with WebGL enabled. Press **Space** to pause time while giving orders, or **Esc** to save your game.

<figure><a href="/assets/img/underfoot/seeded-yard.png"><img src="/assets/img/underfoot/seeded-yard.png" alt="Overhead view of a grassy yard with a dotted trail from the home colony to a flower" width="1366" height="768" /></a><figcaption>A scouting trail leads from the nest to a nearby flower. Rival colonies are visible along the edge of the yard.</figcaption></figure>

## Inside the nest

Sugar and protein go toward raising brood and expanding the nest. A new hatchery lets the colony raise more ants at once, but a growing colony also needs room and food.

<figure><a href="/assets/img/underfoot/full-hatchery.png"><img src="/assets/img/underfoot/full-hatchery.png" alt="Underground tunnels connecting the queen’s chamber, a full brood hatchery and food stores" loading="lazy" width="1366" height="768" /></a><figcaption>The hatchery has five active clutches and the colony is one ant short of its population limit.</figcaption></figure>

## How I built it

The simulation runs in JavaScript. Three.js renders the yard and nest with WebGL, and I use Python to process assets, package the game, and test it in the browser.

[← All projects](/projects/#projects)

</div>
