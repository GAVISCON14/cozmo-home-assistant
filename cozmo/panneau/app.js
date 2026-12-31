// Chemins relatifs : le panneau est servi derrière l'adresse interne de Home Assistant.
import { SPECTACLES, VISAGES, decoder, vignette } from "./catalogue.js";

const API = "../v1/";
const $ = (id) => document.getElementById(id);
const attendre = (ms) => new Promise((r) => setTimeout(r, ms));
const calme = matchMedia("(prefers-reduced-motion: reduce)").matches;
let statut = {}, visages = {}, numeros = [], joue = null;

async function appeler(chemin, corps) {
  const r = await fetch(API + chemin, corps && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corps) });
  const rep = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(rep.error || "l'application Cozmo ne répond pas");
  return rep;
}
const commande = (cmd, champs = {}) => appeler("command", { cmd, ...champs });

// --- Ce que l'on voit quand on appuie ---

let fermeture = null;
function avis(texte, bouton, action) {
  const [p, b] = $("avis").children;
  p.textContent = texte; b.textContent = bouton || ""; b.hidden = !bouton;
  b.onclick = () => { $("avis").hidden = true; action(); };
  $("avis").hidden = false;
  clearTimeout(fermeture); fermeture = setTimeout(() => { $("avis").hidden = true; }, 6000);
}
const marquer = (b, classe) => { b.classList.remove("envoi", "joue", "fait", "rate"); if (classe) b.classList.add(classe); };

// Envoie, puis montre la réponse sur le bouton lui-même.
async function appuyer(b, action, { suivre = false } = {}) {
  if (joue?.b === b) return;
  marquer(b, "envoi");
  try {
    if (!statut.robot_connected) throw new Error("Cozmo n'est pas connecté");
    await action();
    if (suivre) { if (joue) marquer(joue.b); joue = { b, depuis: Date.now(), vu: false }; marquer(b, "joue"); return; }
    marquer(b, "fait");
  } catch (e) {
    marquer(b, "rate"); avis(e.message.charAt(0).toUpperCase() + e.message.slice(1) + ".");
  }
  await attendre(1300);
  marquer(b);
}

function icone(zone, dessin, nom, action) {
  const b = document.createElement("button"), i = document.createElement("i"), s = document.createElement("span");
  b.type = "button"; i.append(dessin); s.textContent = nom; b.append(i, s);
  b.addEventListener("click", () => action(b));
  zone.append(b);
  return b;
}

// --- Jouer ---

const THEMES = { "Pour s'amuser": "🎉 S'amuser", "Il imite un animal": "🐾 Animaux", "Ses humeurs": "💛 Humeurs", "Il fait peur": "🧛 Il fait peur" };

function jouer(b, briques, fois = 1) {
  const bouge = briques.some((x) => x.sorte === "animation" || x.sorte === "roues");
  const lancer = (suite, tours) => appuyer(b, () => appeler("numeros/essayer", { briques: suite, fois: tours }), { suivre: true });
  // Sur son socle, il ne joue pas les spectacles : proposer d'en sortir.
  if (statut.on_charger && bouge && briques[0].sorte !== "sortir_socle") {
    marquer(b, "rate"); setTimeout(() => marquer(b), 1300);
    return avis("Cozmo est sur son socle, il ne peut pas bouger.", "🚪 Sortir et jouer",
      () => lancer([{ sorte: "sortir_socle" }, ...Array(fois).fill(briques).flat()].slice(0, 40), 1));
  }
  return lancer(briques, fois);
}
function theme(choisi) {
  for (const b of $("themes").children) b.setAttribute("aria-pressed", b.dataset.theme === choisi);
  $("spectacles").replaceChildren();
  if (choisi === "numeros") {
    for (const n of numeros) icone($("spectacles"), n.icone || "🧱", n.nom, (b) => jouer(b, n.briques, n.fois));
  } else {
    for (const [id, [dessin, nom]] of Object.entries(SPECTACLES[choisi])) icone($("spectacles"), dessin, nom, (b) => jouer(b, [{ sorte: "animation", animation: id }]));
  }
}
for (const [id, nom] of [...Object.entries(THEMES), ["numeros", "🧱 Numéros"]]) {
  const b = document.createElement("button");
  b.type = "button"; b.dataset.theme = id; b.textContent = nom;
  b.addEventListener("click", () => { theme(id); b.scrollIntoView({ inline: "center", block: "nearest" }); });
  $("themes").append(b);
}
theme("Pour s'amuser");

// --- L'écran de Cozmo, en haut ---

const toile = $("yeux").getContext("2d");
let affiche = "neutral", cligne = 0;
function dessinerYeux(ouvert = 1) {
  const im = visages[affiche];
  toile.fillStyle = "#050a10"; toile.fillRect(0, 0, 512, 256);
  if (!im) return;
  toile.imageSmoothingEnabled = false;
  toile.drawImage(im, 0, im.milieu * 4 * (1 - ouvert), 512, 256 * ouvert);
  toile.fillStyle = "rgba(5,10,16,.55)";
  for (let y = 4; y < 256; y += 8) toile.fillRect(0, y, 512, 4);
}
async function clignerVers(nom) {
  const tour = ++cligne;
  for (const o of calme ? [1] : [0.6, 0.2, 0.06, 0.2, 0.6, 1]) {
    if (tour !== cligne) return;
    if (o === 0.06 || calme) affiche = nom;
    dessinerYeux(o); await attendre(40);
  }
}
setInterval(() => { if (!calme && affiche !== "asleep") clignerVers(affiche); }, 4200);

function choisirVisage(nom) {
  for (const b of $("grille-visages").children) b.classList.toggle("choisi", b.dataset.nom === nom);
  if (nom !== affiche) clignerVers(nom);
}

// --- Parler, conduire ---

for (const [form, champ, faire] of [["dire", "texte", (t) => commande("speak", { text: t })], ["ecrire", "mots", (t) => commande("texte", { texte: t })]]) {
  $(form).addEventListener("submit", (e) => {
    e.preventDefault();
    const t = $(champ).value.trim();
    if (t || form === "ecrire") appuyer(e.target.querySelector("button"), () => faire(t));
  });
}
document.querySelectorAll("[data-cmd]").forEach((b) => b.addEventListener("click", () => appuyer(b, () => commande(b.dataset.cmd))));
document.querySelectorAll("[data-roues]").forEach((b) => b.addEventListener("click", () => {
  const [left, right] = b.dataset.roues.split(",").map(Number);
  commande("drive", { left, right, duration: 0.5 }).catch((e) => avis(e.message));
}));
$("stop").addEventListener("click", () => commande("stop").then(() => { if (joue) marquer(joue.b); joue = null; avis("Arrêté !"); }).catch((e) => avis(e.message)));

// --- Onglets ---

const VUES = ["jouer", "visages", "parler", "conduire"];
function vue(nom) {
  for (const v of VUES) $(v).hidden = v !== nom;
  for (const b of $("onglets").children) b.setAttribute("aria-pressed", b.dataset.vue === nom);
  scrollTo(0, 0);
}
for (const b of $("onglets").children) b.addEventListener("click", () => vue(b.dataset.vue));
vue("jouer");

// --- État ---

function phrase(s) {
  if (!s.robot_connected) return "Pas connecté";
  const batterie = s.battery_percent != null ? ` · ${s.battery_percent} %` : "";
  if (s.numero) return "Il joue !" + batterie;
  if (s.veille) return "Il se repose sur son socle" + batterie;
  return (s.on_charger ? "Sur son socle" : "Prêt à jouer") + batterie;
}
async function rafraichir() {
  try {
    statut = await appeler("status");
    $("etat").textContent = phrase(statut);
    if (statut.retour_socle) $("socle").textContent = `${statut.retour_socle.charAt(0).toUpperCase()}${statut.retour_socle.slice(1)}. Pour bien y revenir, il doit en partir seul, sans être porté.`;
    if (statut.face) choisirVisage(statut.face);
  } catch { statut = {}; $("etat").textContent = "L'application Cozmo ne répond pas"; }
  if (!joue) return;
  joue.vu ||= !!statut.numero;
  // Fini quand Cozmo l'a joué, ou s'il ne l'a jamais commencé.
  if (!statut.numero && (joue.vu || Date.now() - joue.depuis > 2500)) {
    const { b } = joue; joue = null;
    marquer(b, "fait"); setTimeout(() => { if (joue?.b !== b) marquer(b); }, 1300);
  }
}
$("camera").addEventListener("load", () => { $("camera").hidden = false; $("sanscamera").hidden = true; });
$("camera").addEventListener("error", () => { $("camera").hidden = true; $("sanscamera").hidden = false; });
setInterval(() => { if (!$("conduire").hidden) $("camera").src = API + "camera.jpg?t=" + Date.now(); }, 1000);

const bases = await (await fetch("visages.json")).json();
visages = Object.fromEntries(Object.entries(bases).map(([n, b]) => [n, decoder(b)]));
for (const [nom, titre] of Object.entries(VISAGES)) {
  icone($("grille-visages"), vignette(bases, nom), titre, (b) => appuyer(b, async () => { await commande("face", { expression: nom }); statut.face = nom; choisirVisage(nom); })).dataset.nom = nom;
}
dessinerYeux();
rafraichir();
(async function suivre() { for (;;) { await attendre(joue ? 700 : 2500); await rafraichir(); } })();
appeler("numeros").then((r) => { numeros = [...r.numeros, ...(r.modeles || [])]; }).catch(() => {});
