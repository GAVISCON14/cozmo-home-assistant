// Chemins relatifs : le panneau est servi derrière l'adresse interne de Home Assistant.
const API = "../v1/";
const $ = (id) => document.getElementById(id);
const etat = (texte) => { $("etat").textContent = texte; };

async function envoyer(cmd, champs = {}) {
  try {
    const r = await fetch(API + "command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ cmd, ...champs }),
    });
    if (!r.ok) throw new Error("commande refusée");
  } catch (e) { etat("Problème : " + e.message); }
}

function bouton(zone, texte, action) {
  const b = document.createElement("button");
  b.type = "button"; b.textContent = texte; b.addEventListener("click", action);
  $(zone).append(b);
}

const VISAGES = { neutral: "Normal", happiness: "Content", excitement: "Excité", surprise: "Surpris", amazement: "Émerveillé",
  sadness: "Triste", anger: "Fâché", fear: "Peur", confusion: "Perdu", boredom: "Ennui", tiredness: "Fatigué", asleep: "Endormi" };
for (const [id, nom] of Object.entries(VISAGES)) bouton("visages", nom, () => envoyer("face", { expression: id }));

const ANIMATIONS = { hello: "Bonjour", happy: "Content", curious: "Curieux", celebrate: "Victoire", dance: "Danser",
  pounce: "Bondir", bored: "S'ennuyer", sleep: "S'endormir" };
for (const [id, nom] of Object.entries(ANIMATIONS)) bouton("animations", nom, () => envoyer("play_command", { name: id }));

document.querySelectorAll("[data-cmd]").forEach((b) => b.addEventListener("click", () => envoyer(b.dataset.cmd)));
document.querySelectorAll("[data-roues]").forEach((b) => b.addEventListener("click", () => {
  const [left, right] = b.dataset.roues.split(",").map(Number);
  envoyer("drive", { left, right, duration: 0.5 });
}));
$("parler").addEventListener("submit", (e) => {
  e.preventDefault();
  const text = $("texte").value.trim();
  if (text) envoyer("speak", { text });
});

$("ecrire").addEventListener("submit", (e) => {
  e.preventDefault();
  envoyer("texte", { texte: $("mots").value.trim() });
});

async function rafraichir() {
  try {
    const s = await (await fetch(API + "status")).json();
    if (!s.robot_connected) etat("Cozmo n'est pas connecté." + (s.last_error ? " " + s.last_error : ""));
    else etat("Connecté" + (s.battery_percent != null ? `, batterie ${s.battery_percent} %` : "") + (s.on_charger ? ", sur son socle" : ""));
    if (s.robot_connected && s.retour_socle) $("socle").textContent = "État : " + s.retour_socle + ". Il doit partir de son socle, sans être soulevé, pour savoir y revenir.";
  } catch { etat("L'application Cozmo ne répond pas."); }
}
$("camera").addEventListener("load", () => { $("camera").hidden = false; $("sanscamera").hidden = true; });
$("camera").addEventListener("error", () => { $("camera").hidden = true; $("sanscamera").hidden = false; });
rafraichir();
setInterval(rafraichir, 3000);
setInterval(() => { $("camera").src = API + "camera.jpg?t=" + Date.now(); }, 1000);
