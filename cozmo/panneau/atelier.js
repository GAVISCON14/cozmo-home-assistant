// Chemins relatifs : le panneau est servi derrière l'adresse interne de Home Assistant.
import { Scene, vignette } from "./cozmo3d.js";

const API = "../v1/";
const $ = (id) => document.getElementById(id);
const creer = (balise, classe, texte) => {
  const e = document.createElement(balise);
  if (classe) e.className = classe;
  if (texte) e.textContent = texte;
  if (balise === "button") e.type = "button";
  return e;
};

const VISAGES = { neutral: "Normal", happiness: "Content", excitement: "Excité", amazement: "Émerveillé", surprise: "Surpris",
  pleading: "Suppliant", vulnerability: "Fragile", confusion: "Perdu", skepticism: "Sceptique", suspicion: "Méfiant",
  annoyance: "Agacé", anger: "Fâché", fury: "Furieux", disgust: "Dégoûté", rejection: "Vexé", sadness: "Triste",
  disappointment: "Déçu", despair: "Désespéré", guilt: "Coupable", embarrassment: "Gêné", fear: "Peur", horror: "Horrifié",
  boredom: "Ennui", tiredness: "Fatigué", asleep: "Endormi" };
const ANIMATIONS = { hello: ["👋", "Bonjour"], happy: ["😄", "Content"], curious: ["🔍", "Curieux"], celebrate: ["🏆", "Victoire"],
  dance: ["💃", "Danser"], pounce: ["🐱", "Bondir"], bored: ["🥱", "S'ennuyer"], blink: ["😉", "Cligner"],
  sleep: ["😴", "S'endormir"], wake: ["⏰", "Se réveiller"] };
const COULEURS = { "#ff1744": "Rouge", "#ff6d00": "Orange", "#ffd600": "Jaune", "#00c853": "Vert", "#00e5ff": "Turquoise",
  "#2962ff": "Bleu", "#d500f9": "Violet", "#ff4081": "Rose", "#ffffff": "Blanc" };
const EFFETS = { fixe: ["💡", "Allumées"], clignote: ["✨", "Clignotent"], respire: ["🌊", "Respirent"], eteint: ["🌑", "Éteintes"] };
const SENS = { avancer: ["⬆️", "Avancer"], reculer: ["⬇️", "Reculer"], gauche: ["↩️", "À gauche"], droite: ["↪️", "À droite"] };
const VITESSES = { lente: ["🐢", "Lent"], normale: ["🚶", "Normal"], rapide: ["🐇", "Rapide"] };
const HAUTEURS = { haut: ["⬆️", "En haut"], milieu: ["➡️", "Au milieu"], bas: ["⬇️", "En bas"] };
const REGARDS = { haut: ["⬆️", "En haut"], droit: ["➡️", "Tout droit"], bas: ["⬇️", "En bas"] };

const tuiles = (cle, options) => ({ type: "tuiles", cle, options });
const curseur = (cle, min, max, pas, unite) => ({ type: "curseur", cle, min, max, pas, unite });
const tourne = (b) => b.sens === "gauche" || b.sens === "droite";
const secondes = (n) => `${String(n).replace(".", ",")} seconde${n >= 2 ? "s" : ""}`;

// c : assez foncé pour que le texte blanc se lise.
const SORTES = {
  visage: { i: "😀", nom: "Visage", c: "#7a43c9", depart: { visage: "happiness" }, dit: (b) => VISAGES[b.visage], reglages: () => [{ type: "visages" }] },
  parler: { i: "💬", nom: "Parler", c: "#1b7f4b", depart: { texte: "Coucou !" }, dit: (b) => `« ${b.texte} »`, reglages: () => [{ type: "texte", max: 400 }] },
  ecrire: { i: "✏️", nom: "Écrire", c: "#0a7a80", depart: { texte: "Salut", secondes: 3 }, dit: (b) => b.texte,
    reglages: () => [{ type: "texte", max: 200 }, curseur("secondes", 1, 15, 1, secondes)] },
  lumieres: { i: "💡", nom: "Lumières", c: "#a85a00", depart: { mode: "fixe", couleur: "#2962ff" }, dit: (b) => `Lumières : ${EFFETS[b.mode][1].toLowerCase()}`,
    reglages: (b) => [tuiles("mode", EFFETS), ...(b.mode === "eteint" ? [] : [{ type: "couleurs" }])] },
  tete: { i: "🙂", nom: "Tête", c: "#1f62b8", depart: { position: "haut" }, dit: (b) => `Tête : ${REGARDS[b.position][1].toLowerCase()}`, reglages: () => [tuiles("position", REGARDS)] },
  bras: { i: "💪", nom: "Bras", c: "#1f62b8", depart: { position: "haut" }, dit: (b) => `Bras : ${HAUTEURS[b.position][1].toLowerCase()}`, reglages: () => [tuiles("position", HAUTEURS)] },
  roues: { i: "🚗", nom: "Rouler", c: "#c0304f", depart: { sens: "avancer", valeur: 10, vitesse: "normale" },
    dit: (b) => `${SENS[b.sens][1]}, ${tourne(b) ? tour(b.valeur) : `${b.valeur} cm`}`,
    reglages: (b) => [tuiles("sens", SENS), tourne(b) ? curseur("valeur", 45, 720, 45, tour) : curseur("valeur", 1, 50, 1, (n) => `${n} cm`), tuiles("vitesse", VITESSES)] },
  animation: { i: "🎬", nom: "Spectacle", c: "#7a43c9", depart: { animation: "dance" }, dit: (b) => ANIMATIONS[b.animation][1], reglages: () => [tuiles("animation", ANIMATIONS)] },
  attendre: { i: "⏳", nom: "Attendre", c: "#54647a", depart: { secondes: 1 }, dit: (b) => secondes(b.secondes), reglages: () => [curseur("secondes", 0.5, 15, 0.5, secondes)] },
  sortir_socle: { i: "🚪", nom: "Sortir du socle", c: "#54647a", depart: {}, reglages: () => [] },
  retour_socle: { i: "🏠", nom: "Rentrer au socle", c: "#54647a", depart: {}, reglages: () => [] },
};
function tour(d) { return { 90: "un quart de tour", 180: "un demi-tour", 360: "un tour", 720: "deux tours" }[d] || `${d}°`; }

let scene = null, briques = [], fois = 1, ancien = "", garde = "", ouverte = null;

async function appeler(chemin, corps) {
  const r = await fetch(API + chemin, corps && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corps) });
  const rep = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(rep.error || "l'application Cozmo ne répond pas");
  return rep;
}
const phrase = (e) => e.message.charAt(0).toUpperCase() + e.message.slice(1) + ".";
const dire = (t) => { $("message").textContent = t; };
const contenu = () => ({ nom: $("nom").value.trim(), fois, briques });
const change = () => JSON.stringify(contenu()) !== garde;

// Il faut appuyer deux fois pour effacer quelque chose.
function deuxFois(b, question, action) {
  let avant = null;
  const calmer = () => { if (avant !== null) { b.textContent = avant; avant = null; } };
  b.addEventListener("click", (e) => {
    e.preventDefault();
    if (avant !== null || !question()) { calmer(); return action(); }
    avant = b.textContent; b.textContent = question();
    setTimeout(calmer, 4000);
  });
}

// --- Cozmo virtuel ---

const montrer = (positions) => [...$("pile").querySelectorAll(".brique")].forEach((e, i) => {
  e.classList.toggle("joue", positions.includes(i));
  if (positions[0] === i) e.scrollIntoView({ block: "nearest" });
});
const regarder = (n) => scene?.jouer(structuredClone(n), n.briques === briques ? montrer : undefined);
// Chaque réglage se voit tout de suite.
function essai(b) {
  if (!scene) return;
  scene.arreter(); montrer([]);
  if (b.sorte === "sortir_socle") scene.remettre(true);
  else if (b.sorte === "retour_socle") { scene.remettre(false); scene.z = 14; scene.x = 6; } else if (scene.auSocle) scene.remettre(false);
  scene.ecran.texte = null;
  scene.regarderDe(b.sorte === "lumieres" ? "dos" : "face");  // ses lumières sont dans son dos
  scene.brique({ ...b }).catch(() => {});
}
async function jouerPourDeVrai(n, vers) {
  try {
    await appeler("numeros/essayer", { nom: n.nom, fois: n.fois, briques: n.briques });
    vers("Regarde Cozmo !"); regarder(n);
  } catch (e) { vers(phrase(e)); }
}

// --- Réglages d'une brique ---

function reglage(b, r) {
  const changer = (cle, v, redessiner = true) => { b[cle] = v; if (redessiner) dessiner(); essai(b); };
  if (r.type === "tuiles" || r.type === "visages") {
    const d = creer("div", "choix" + (r.type === "visages" ? " visages" : "")), cle = r.cle || "visage";
    for (const [v, o] of Object.entries(r.options || VISAGES)) {
      const t = creer("button");
      t.setAttribute("aria-pressed", b[cle] === v);
      if (r.options) t.append(creer("b", "", o[0]), creer("span", "", o[1]));
      else t.append(...(scene ? [vignette(scene.visages, v)] : []), creer("span", "", o));
      t.addEventListener("click", () => {
        if (cle === "sens" && tourne(b) !== tourne({ sens: v })) b.valeur = tourne({ sens: v }) ? 90 : 10;
        const haut = d.scrollTop;
        changer(cle, v);
        const neuf = $("pile").querySelector(".visages"); if (neuf && r.type === "visages") neuf.scrollTop = haut;
      });
      d.append(t);
    }
    return d;
  }
  if (r.type === "couleurs") {
    const d = creer("div", "choix couleurs");
    for (const [code, nom] of Object.entries(COULEURS)) {
      const t = creer("button");
      t.style.background = code; t.setAttribute("aria-label", nom); t.setAttribute("aria-pressed", b.couleur === code);
      t.addEventListener("click", () => changer("couleur", code));
      d.append(t);
    }
    return d;
  }
  const i = creer("input");
  if (r.type === "texte") {
    Object.assign(i, { type: "text", maxLength: r.max, value: b.texte });
    i.setAttribute("aria-label", "Texte");
    i.addEventListener("input", () => { b.texte = i.value; resumer(b); });
    i.addEventListener("change", () => essai(b));
    return i;
  }
  const l = creer("label", "curseur"), v = creer("span", "", r.unite(b[r.cle]));
  Object.assign(i, { type: "range", min: r.min, max: Math.max(r.max, b[r.cle]), step: r.pas });
  i.value = b[r.cle];
  i.setAttribute("aria-label", r.cle === "secondes" ? "Durée" : "Combien");
  i.addEventListener("input", () => { b[r.cle] = i.valueAsNumber; v.textContent = r.unite(b[r.cle]); resumer(b); });
  i.addEventListener("change", () => essai(b));
  l.append(i, v);
  return l;
}
function resumer(b) {
  const e = $("pile").querySelectorAll(".ouvrir > span")[briques.indexOf(b)], s = SORTES[b.sorte];
  if (e) e.textContent = s.dit ? s.dit(b) : s.nom;
}

// --- La pile ---

function attraper(poignee, li, b) {
  poignee.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    poignee.setPointerCapture(e.pointerId);
    li.classList.add("prise");
    const bouger = (m) => {
      const i = briques.indexOf(b), tous = [...$("pile").querySelectorAll(".brique")];
      const milieu = (k) => { const c = tous[k].getBoundingClientRect(); return c.top + c.height / 2; };
      const j = i > 0 && m.clientY < milieu(i - 1) ? i - 1 : i < tous.length - 1 && m.clientY > milieu(i + 1) ? i + 1 : i;
      if (j === i) return;
      // On déplace les briques voisines, jamais celle qu'on tient : le doigt ne la lâche pas.
      [briques[i], briques[j]] = [briques[j], briques[i]];
      const autre = tous[j];
      if (j < i) li.after(autre); else li.before(autre);
    };
    const lacher = () => { poignee.removeEventListener("pointermove", bouger); dessiner(); };
    poignee.addEventListener("pointermove", bouger);
    poignee.addEventListener("pointerup", lacher, { once: true });
    poignee.addEventListener("pointercancel", lacher, { once: true });
  });
  poignee.addEventListener("keydown", (e) => {
    const pas = { ArrowUp: -1, ArrowDown: 1 }[e.key], i = briques.indexOf(b);
    if (!pas || !briques[i + pas]) return;
    e.preventDefault();
    [briques[i], briques[i + pas]] = [briques[i + pas], briques[i]];
    dessiner(); $("pile").querySelectorAll(".poignee")[i + pas].focus();
  });
}

function dessiner() {
  $("pile").replaceChildren(...briques.flatMap((b, i) => {
    const s = SORTES[b.sorte], li = creer("li", "brique"), tete = creer("div", "tete");
    li.style.setProperty("--c", s.c);
    const poignee = creer("button", "poignee", "⠿"), ouvrir = creer("button", "ouvrir"), enlever = creer("button", "enlever", "✕");
    poignee.setAttribute("aria-label", `Déplacer ${s.nom}`); enlever.setAttribute("aria-label", `Enlever ${s.nom}`);
    ouvrir.setAttribute("aria-expanded", b === ouverte);
    ouvrir.append(creer("i", "", s.i), creer("span", "", s.dit ? s.dit(b) : s.nom));
    if (b.sorte === "visage" && scene) ouvrir.append(vignette(scene.visages, b.visage));
    if (b.sorte === "lumieres" && b.mode !== "eteint") { const p = creer("div", "pastille"); p.style.background = b.couleur; ouvrir.append(p); }
    ouvrir.addEventListener("click", () => { ouverte = b === ouverte ? null : b; dessiner(); if (ouverte) essai(b); });
    enlever.addEventListener("click", () => { briques.splice(i, 1); dessiner(); });
    attraper(poignee, li, b);
    tete.append(poignee, ouvrir, enlever); li.append(tete);
    const r = b === ouverte ? s.reglages(b) : [];
    if (r.length) { const d = creer("div", "reglages"); d.append(...r.map((x) => reglage(b, x))); li.append(d); }
    if (i === briques.length - 1) return [li];
    const entre = creer("li"), lien = creer("button", "lien", b.ensemble ? "🔗 en même temps" : "↓ puis");
    lien.setAttribute("aria-pressed", !!b.ensemble);
    lien.title = "Changer : l'une après l'autre, ou en même temps";
    lien.addEventListener("click", () => { b.ensemble = !b.ensemble; dessiner(); });
    entre.append(lien);
    return [li, entre];
  }));
  $("vide").hidden = briques.length > 0;
  $("fois").textContent = `${fois} fois`;
  $("moins").disabled = fois <= 1; $("plus").disabled = fois >= 10;
}

// --- Les deux vues ---

function vue(edition) {
  for (const [id, voir] of [["vue-liste", !edition], ["vue-edition", edition], ["lecture", edition], ["palette", edition]]) $(id).hidden = !voir;
  scene?.arreter(); scene?.remettre(false); scrollTo(0, 0);
}
function ouvrir(n) {
  ancien = n ? n.nom : ""; fois = n ? n.fois : 1; briques = n ? structuredClone(n.briques) : []; ouverte = null;
  $("nom").value = ancien; $("titre").textContent = n ? "Mon numéro" : "Nouveau numéro";
  $("jeter").hidden = !n;
  garde = JSON.stringify(contenu());
  dire(""); dessiner(); vue(true);
}
async function lister() {
  $("titre").textContent = "L'Atelier de Cozmo"; vue(false);
  try {
    const { numeros } = await appeler("numeros");
    $("liste").replaceChildren(...numeros.map((n) => {
      const li = creer("li"), apercu = creer("div", "apercu"), rang = creer("div", "rang");
      for (const b of n.briques) { const p = creer("span", "", SORTES[b.sorte].i); p.style.setProperty("--c", SORTES[b.sorte].c); p.title = SORTES[b.sorte].nom; apercu.append(p); }
      const voir = creer("button", "gros vert", "▶ Regarder"), vrai = creer("button", "gros bleu", "🤖 En vrai"), changer = creer("button", "gros", "✏️ Changer");
      changer.style.background = "#54647a";
      voir.addEventListener("click", () => { scrollTo(0, 0); regarder(n); });
      vrai.addEventListener("click", () => { scrollTo(0, 0); jouerPourDeVrai(n, (t) => { $("etat").textContent = t; }); });
      changer.addEventListener("click", () => ouvrir(n));
      rang.append(voir, vrai, changer); li.append(creer("strong", "", n.nom), apercu, rang);
      return li;
    }));
  } catch (e) { $("etat").textContent = phrase(e); }
}

for (const [sorte, s] of Object.entries(SORTES)) {
  const b = creer("button");
  b.style.setProperty("--c", s.c); b.append(creer("i", "", s.i), s.nom);
  b.addEventListener("click", () => {
    const neuve = { sorte, ensemble: false, ...s.depart };
    briques.push(neuve); ouverte = neuve;
    dessiner(); dire(""); essai(neuve);
    $("pile").lastElementChild.scrollIntoView({ block: "center" });
  });
  $("palette").append(b);
}
$("nouveau").addEventListener("click", () => ouvrir(null));
$("moins").addEventListener("click", () => { fois--; dessiner(); });
$("plus").addEventListener("click", () => { fois++; dessiner(); });
$("regarder").addEventListener("click", () => (briques.length ? regarder({ fois, briques }) : dire("Ajoute d'abord une brique.")));
$("vrai").addEventListener("click", () => jouerPourDeVrai({ nom: $("nom").value, fois, briques }, dire));
$("stop").addEventListener("click", () => { scene?.arreter(); montrer([]); appeler("command", { cmd: "stop" }).then(() => dire("Arrêté !")).catch((e) => dire(phrase(e))); });
$("enregistrer").addEventListener("click", async () => {
  try {
    const { nom } = await appeler("numeros", { ...contenu(), ancien });
    ancien = nom; $("nom").value = nom; $("jeter").hidden = false; garde = JSON.stringify(contenu());
    dire(`« ${nom} » est gardé !`);
  } catch (e) { dire(phrase(e)); }
});
deuxFois($("jeter"), () => "Appuie encore pour le jeter", () => appeler("numeros/supprimer", { nom: ancien }).then(lister).catch((e) => dire(phrase(e))));
$("retour").addEventListener("click", (e) => {
  if ($("vue-edition").hidden) return;
  e.preventDefault();
  if (change() && $("retour").dataset.sur !== "1") {
    dire("Ton numéro n'est pas gardé. Touche encore ← pour le quitter quand même.");
    $("retour").dataset.sur = "1"; setTimeout(() => { $("retour").dataset.sur = ""; }, 5000);
    return;
  }
  $("retour").dataset.sur = ""; lister();
});

async function rafraichir() {
  try {
    const s = await appeler("status");
    $("etat").textContent = !s.robot_connected ? "Le vrai Cozmo n'est pas connecté" : s.numero ? "Le vrai Cozmo joue !"
      : s.on_charger ? "Le vrai Cozmo est sur son socle : il ne roulera pas" : "Le vrai Cozmo est prêt";
  } catch { $("etat").textContent = "L'application Cozmo ne répond pas"; }
}
try { scene = await Scene.creer($("scene")); } catch (e) {
  console.error(e);
  $("scene").replaceChildren(creer("p", "panne", "Le Cozmo en 3D ne marche pas sur cet écran. Tu peux quand même empiler des briques."));
}
await lister();
rafraichir(); setInterval(rafraichir, 3000);
