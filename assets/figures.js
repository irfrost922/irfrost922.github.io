const figures = [
  ["boom.png", "ATLAS event display", "Particle tracks radiating from a collision inside the ATLAS detector"],
  ["kinematics/invmass.png", "Dimuon invariant mass", "A peak near 91 GeV in data and simulation"],
  ["fake/photon.png", "Photon conversion study", "Diphoton and electron–photon candidate counts by invariant mass"],
];
const controls = document.querySelector(".display .controls");
const plot = document.getElementById("figure-img");
let currentFigure = 0;
controls.hidden = false;
controls.querySelectorAll("button").forEach((button, index) => {
  button.addEventListener("click", () => {
    currentFigure = (currentFigure + (index ? 1 : -1) + figures.length) % figures.length;
    const [file, title, alt] = figures[currentFigure];
    plot.src = "/assets/img/" + file;
    plot.alt = alt;
    plot.classList.toggle("chart", currentFigure !== 0);
    document.getElementById("figure-link").href = plot.src;
    document.getElementById("figure-title").textContent = "0" + (currentFigure + 1) + " / 03   " + title;
  });
});
