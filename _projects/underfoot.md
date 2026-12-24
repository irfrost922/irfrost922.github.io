---
layout: default
title: Underfoot
permalink: /projects/underfoot/
description: A browser-based strategy game that simulates individual ants, rival colonies and changing weather in a 3D yard.
area: Game development
category: projects
importance: 7
---

<link rel="stylesheet" href="/assets/portfolio.css" />

<p class="eyebrow"><a href="/projects/#projects">Projects</a> &nbsp; / &nbsp; Game development</p>
<h1>Underfoot</h1>

<div class="prose" markdown="1">

Underfoot is a real-time strategy game I’m building in JavaScript and Three.js. The simulation tracks individual black garden ants as they move between a 3D yard and an underground nest. A worker carrying food has to make it home before the colony can use that food to raise brood or expand the nest.

## How workers follow trails

Each pheromone trail is a sequence of points. I store the distance from the nest at each point so the simulation can calculate a worker’s position anywhere along the route. Several groups can share the first stretch of a trail, then split at a fork to forage or raid a rival nest.

Rain can wash out a trail while workers are still on it. Stranded ants spiral around their last position. Once the storm passes, they have 20 seconds of simulated time to reconnect. If another worker marks a fresh trail within range, they can follow it home.

<figure><a href="/assets/img/underfoot/seeded-yard.png"><img src="/assets/img/underfoot/seeded-yard.png" alt="Overhead view of a grassy yard with a dotted trail from the home colony to a flower" width="1366" height="768" /></a><figcaption>A map seed reproduces the starting layout of nests, resources and terrain. Weather varies independently between runs.</figcaption></figure>

## Simulating a colony

The yard and underground views share the same simulation. Foraging continues while the nest is on screen, and brood develops while the camera follows workers outside. Rival colonies use their own food reserves, available workers and nearby targets to decide when to expand, forage or attack.

I split each frame’s elapsed simulation time into steps of at most 40 milliseconds. At four times normal speed, for example, a 25-millisecond frame advances the simulation by 100 milliseconds. The game checks movement and interactions in three steps of 40, 40 and 20 milliseconds.

<figure><a href="/assets/img/underfoot/full-hatchery.png"><img src="/assets/img/underfoot/full-hatchery.png" alt="Underground tunnels connecting the queen’s chamber, a full brood hatchery and food stores" loading="lazy" width="1366" height="768" /></a><figcaption>The hatchery has five active clutches and the colony is one ant short of its population limit.</figcaption></figure>

## Rendering the yard

I use Three.js and WebGL to draw repeated shapes in batches. With instanced rendering, ants share geometry for their bodies and legs while each part keeps its own position, rotation and scale. I group grass and rocks by region so the renderer can skip whole patches outside the camera’s view.

## Saving and testing

A nest keeps a list of its workers, and each worker points back to its nest. To preserve those circular references in a JSON save, I give each object an ID and store it once. Loading a campaign reconnects those IDs so workers resume their routes with their cargo and queued orders intact.

I use Python to package the game into a single HTML file that runs offline. Automated browser tests check that a seed reproduces the same yard, hatcheries enforce their capacity limits, and storms affect the colony as expected.

[Play Underfoot in the browser ↗](https://github.sickofmeaning.com/games/underfoot/Underfoot.html)

[← All projects](/projects/#projects)

</div>
