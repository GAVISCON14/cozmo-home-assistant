// Chemins relatifs : le panneau est servi derrière l'adresse interne de Home Assistant.
import { ANIMATIONS, SPECTACLES, VISAGES, decoder, vignette } from "./catalogue.js";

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
async function appuyer(b, action, { suivre = false, sansCozmo = false } = {}) {
  if (joue?.b === b) return;
  marquer(b, "envoi");
  try {
    if (!sansCozmo && !statut.robot_connected) throw new Error("Cozmo n'est pas connecté");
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

// --- Phrases de l'enceinte et réactions ---

const creer = (balise, classe, texte) => {
  const e = document.createElement(balise);
  if (classe) e.className = classe;
  if (texte) e.textContent = texte;
  if (balise === "button") e.type = "button";
  return e;
};
const SORTES = { numero: ["🧱", "Un numéro"], spectacle: ["🎬", "Un spectacle"], dire: ["💬", "Il parle"], maison: ["🏠", "Une automatisation"] };
const DESSINS = [[/bonjour/i, "👋"], [/danse/i, "💃"], [/blague/i, "😂"], [/pile/i, "🪙"], [/météo|temps/i, "🌤️"], [/rentre/i, "🏠"], [/sors/i, "🚪"], [/nuit|dodo/i, "🌙"], [/ça va|humeur/i, "😊"]];
let maison = null, edition = null, attente = null;

function dessinDe(a) {
  if (a.sorte === "numero") return numeros.find((n) => n.nom === a.valeur)?.icone || "🧱";
  if (a.sorte === "spectacle") return ANIMATIONS[a.valeur]?.[0] || "🎬";
  if (a.sorte === "dire") return "💬";
  return DESSINS.find(([r]) => r.test(a.titre))?.[1] || (a.sorte === "autre" ? "🤖" : "🏠");
}
function effetDe(a) {
  if (a.manque) return [a.sorte === "numero" ? `Le numéro « ${a.titre} » n'existe plus` : "Cette automatisation n'existe plus", ""];
  if (a.sorte === "numero") return [`Numéro « ${a.titre} »`, ""];
  if (a.sorte === "spectacle") return [`Spectacle « ${ANIMATIONS[a.valeur]?.[1] || a.valeur} »`, ""];
  if (a.sorte === "dire") return ["Il dit", `« ${a.titre} »`];
  return [a.titre || "Cozmo réagit", a.detail];
}
function carte(zone, dessin, titres, effet, detail, classe) {
  const li = creer("li", classe), t = creer("div", "texte");
  for (const [n, x] of titres.entries()) t.append(creer(n ? "small" : "b", "", x));
  t.append(creer("span", "", effet));
  if (detail) t.append(creer("small", "", detail));
  li.append(creer("i", "", dessin), t);
  zone.append(li);
  return li;
}
function dessinerPhrases() {
  const zone = $("liste-phrases"); zone.replaceChildren();
  for (const p of maison.phrases) {
    const [effet, detail] = effetDe(p.action);
    const li = carte(zone, dessinDe(p.action), p.phrases.map((x, n) => (n ? `ou « ${x} »` : `« ${x} »`)), effet + (p.active ? "" : " (coupée)"), detail, p.action.manque ? "manque" : "");
    const boutons = creer("div", "gestes"), va = creer("button", "va", "▶");
    va.setAttribute("aria-label", `Essayer « ${p.phrases[0]} »`);
    va.addEventListener("click", () => appuyer(va, () => appeler("phrases/essayer", { phrase: p.phrases[0] }), { sansCozmo: true }));
    boutons.append(va);
    if (p.id) {
      const change = creer("button", "", "✏️"), jeter = creer("button", "", "🗑️");
      change.setAttribute("aria-label", `Changer « ${p.phrases[0]} »`); jeter.setAttribute("aria-label", `Supprimer « ${p.phrases[0]} »`);
      change.addEventListener("click", () => ouvrirCreation(p));
      jeter.addEventListener("click", () => avis(`Supprimer « ${p.phrases[0]} » ?`, "Supprimer", () =>
        appeler("phrases/supprimer", { id: p.id }).then(() => chargerPhrases(true)).catch((e) => avis(enPhrase(e)))));
      boutons.append(change, jeter);
    }
    li.append(boutons);
  }
  if (!maison.phrases.length) zone.append(creer("li", "vide", "Pas encore de phrase."));
  const autour = $("liste-reactions"); autour.replaceChildren();
  for (const r of maison.reactions) {
    const li = carte(autour, "🏠", [r.nom], r.active ? "En marche" : "Coupée dans Home Assistant", r.description, r.active ? "" : "coupee");
    const d = creer("details"), ul = creer("ul");
    d.append(creer("summary", "", `Il réagit à ${r.quand.length} événement${r.quand.length > 1 ? "s" : ""}`), ul);
    for (const q of r.quand) { const l = creer("li", "", q.nom); if (q.ecrit) l.append(creer("small", "", `« ${q.ecrit} »`)); ul.append(l); }
    d.open = r.quand.length < 4;
    li.querySelector(".texte").append(d);
  }
  if (!maison.reactions.length) autour.append(creer("li", "vide", "Aucune pour l'instant."));
}
const enPhrase = (e) => e.message.charAt(0).toUpperCase() + e.message.slice(1) + ".";
async function chargerPhrases(encore = false) {
  clearTimeout(attente);
  if (!maison) $("liste-phrases").replaceChildren(creer("li", "vide", "Je demande à Home Assistant…"));
  try { maison = await appeler("phrases"); dessinerPhrases(); } catch (e) {
    if (!maison) $("liste-phrases").replaceChildren(creer("li", "vide", enPhrase(e))); else if (encore) avis(enPhrase(e));
    return;
  }
  const a = maison.apprentissage, avant = $("apprend").dataset.a;
  $("apprend").dataset.a = a;
  $("apprend").hidden = a === "pret" && avant !== "en_cours";
  $("apprend").textContent = { en_cours: "🎓 L'Echo apprend la phrase, encore un petit moment…", manuel: "⚠️ Redémarre la reconnaissance vocale dans Home Assistant pour que l'enceinte apprenne la phrase.", pret: "✅ C'est appris, tu peux parler à l'Echo !" }[a];
  if (a === "en_cours" && !$("phrases").hidden) attente = setTimeout(chargerPhrases, 5000);
}

function choisirSorte(sorte, valeur = "") {
  edition.sorte = sorte; edition.valeur = valeur;
  for (const b of $("sortes").children) b.setAttribute("aria-pressed", b.dataset.sorte === sorte);
  const zone = $("choix"); zone.replaceChildren();
  const grille = (parent, options) => {
    const g = creer("div", "icones"); parent.append(g);
    for (const [id, dessin, nom] of options) {
      const b = icone(g, dessin, nom, () => { edition.valeur = id; for (const x of zone.querySelectorAll(".icones button")) x.classList.toggle("choisi", x === b); });
      b.classList.toggle("choisi", id === edition.valeur);
    }
  };
  if (sorte === "numero") {
    grille(zone, numeros.map((n) => [n.nom, n.icone || "🧱", n.nom]));
    const a = creer("a", "lien", "🧱 Inventer un autre numéro dans l'Atelier ›"); a.href = "atelier.html"; zone.append(a);
  } else if (sorte === "spectacle") {
    zone.append(creer("p", "note", "Un spectacle se joue par terre : sur son socle, Cozmo ne bouge pas."));
    for (const [titre, o] of Object.entries(SPECTACLES)) { zone.append(creer("p", "titre", titre)); grille(zone, Object.entries(o).map(([id, [d, nom]]) => [id, d, nom])); }
  } else if (sorte === "dire") {
    const t = creer("textarea"); t.maxLength = 400; t.rows = 3; t.value = valeur; t.placeholder = "Ce qu'il doit dire"; t.setAttribute("aria-label", "Ce que Cozmo doit dire");
    t.addEventListener("input", () => { edition.valeur = t.value; }); zone.append(t);
  } else if (sorte === "maison") {
    const f = creer("input"), ul = creer("div", "maison"); f.placeholder = "Chercher"; f.setAttribute("aria-label", "Chercher une automatisation"); f.type = "search";
    const tous = [...maison.possibles.automation, ...maison.possibles.script];
    const simple = (t) => t.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
    const remplir = () => {
      ul.replaceChildren();
      const vus = tous.filter((x) => simple(x.nom).includes(simple(f.value.trim())));
      vus.sort((x, y) => (y.id === edition.valeur) - (x.id === edition.valeur));
      for (const x of vus) {
        const b = creer("button", "", x.nom); b.append(creer("small", "", x.id.startsWith("script.") ? "script" : "automatisation"));
        b.setAttribute("aria-pressed", x.id === edition.valeur);
        b.addEventListener("click", () => { edition.valeur = x.id; for (const y of ul.children) y.setAttribute("aria-pressed", y === b); });
        ul.append(b);
      }
      if (!vus.length) ul.append(creer("p", "note", "Rien à ce nom."));
    };
    f.addEventListener("input", remplir); remplir(); zone.append(f, ul);
  }
}
function ouvrirCreation(p) {
  if (!maison) return;
  edition = { id: p?.id || "" };
  $("phrase1").value = p?.phrases[0] || ""; $("phrase2").value = p?.phrases[1] || "";
  $("phrase2").hidden = !p?.phrases[1]; $("autre").hidden = !$("phrase2").hidden;
  const s = p?.action.sorte;
  choisirSorte(s === "automation" || s === "script" ? "maison" : s && s !== "autre" ? s : "numero", p?.action.valeur);
  $("creation").hidden = false; $("nouvelle").hidden = true;
  $("creation").scrollIntoView({ block: "center" });
  if (!p) $("phrase1").focus();
}
const fermerCreation = () => { $("creation").hidden = true; $("nouvelle").hidden = false; };
for (const [id, [dessin, nom]] of Object.entries(SORTES)) {
  const b = creer("button"); b.dataset.sorte = id; b.append(creer("i", "", dessin), nom);
  b.addEventListener("click", () => choisirSorte(id)); $("sortes").append(b);
}
$("nouvelle").addEventListener("click", () => ouvrirCreation());
$("annuler").addEventListener("click", fermerCreation);
$("autre").addEventListener("click", () => { $("phrase2").hidden = false; $("autre").hidden = true; $("phrase2").focus(); });
$("creation").addEventListener("submit", async (e) => {
  e.preventDefault();
  const b = e.target.querySelector(".fin button:last-child"); marquer(b, "envoi"); b.disabled = true;
  try {
    const sorte = edition.sorte === "maison" ? (edition.valeur || "automation").split(".")[0] : edition.sorte;
    await appeler("phrases", { id: edition.id, phrases: [$("phrase1").value, $("phrase2").value], sorte, valeur: edition.valeur });
    fermerCreation(); $("avis").hidden = true; await chargerPhrases(true);
    $("apprend").scrollIntoView({ block: "center" });
  } catch (x) { avis(enPhrase(x)); }
  marquer(b); b.disabled = false;
});

// --- Onglets ---

const VUES = ["jouer", "visages", "parler", "phrases", "conduire"];
function vue(nom) {
  for (const v of VUES) $(v).hidden = v !== nom;
  for (const b of $("onglets").children) b.setAttribute("aria-pressed", b.dataset.vue === nom);
  scrollTo(0, 0);
  if (nom === "phrases") chargerPhrases();
}
for (const b of $("onglets").children) b.addEventListener("click", () => vue(b.dataset.vue));
vue(location.hash === "#phrases" ? "phrases" : "jouer");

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
