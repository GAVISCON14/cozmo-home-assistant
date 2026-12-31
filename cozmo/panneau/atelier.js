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
const SPECTACLES = {
  "Pour s'amuser": { dance: ["💃", "Danser"], fete: ["🥳", "La fête"], orchestre: ["🎻", "Chef d'orchestre"], celebrate: ["🏆", "Victoire"],
    youhou: ["🎢", "Youhou"], pounce: ["🐾", "Bondir"], pompier: ["🚒", "Pompier"], bavard: ["🗣️", "Bavarder"] },
  "Il imite un animal": { chat: ["🐱", "Chat"], chien: ["🐶", "Chien"], canard: ["🦆", "Canard"], poule: ["🐔", "Poule"], coq: ["🐓", "Coq"],
    vache: ["🐮", "Vache"], mouton: ["🐑", "Mouton"], grenouille: ["🐸", "Grenouille"], elephant: ["🐘", "Éléphant"], tigre: ["🐯", "Tigre"], serpent: ["🐍", "Serpent"] },
  "Il fait peur": { vampire: ["🧛", "Vampire"], zombie: ["🧟", "Zombie"], goule: ["👹", "Monstre"] },
  "Ses humeurs": { hello: ["👋", "Bonjour"], happy: ["😄", "Content"], curious: ["🔍", "Curieux"], oui: ["👍", "Oui"], non: ["👎", "Non"], sais_pas: ["🤷", "Sais pas"],
    reflechir: ["🤔", "Réfléchir"], etonne: ["😲", "Étonné"], peur: ["😱", "Avoir peur"], beurk: ["🤢", "Beurk"], enerve: ["😡", "Énervé"], perdu: ["😭", "Perdu"],
    bored: ["🥱", "S'ennuyer"], blink: ["😉", "Cligner"], eternuer: ["🤧", "Éternuer"], hoquet: ["🫨", "Hoquet"], tournis: ["😵", "Tournis"],
    sleep: ["😴", "S'endormir"], wake: ["⏰", "Se réveiller"] },
};
const ANIMATIONS = Object.assign({}, ...Object.values(SPECTACLES));
const COULEURS = { "#ff1744": "Rouge", "#ff6d00": "Orange", "#ffd600": "Jaune", "#00c853": "Vert", "#00e5ff": "Turquoise",
  "#2962ff": "Bleu", "#d500f9": "Violet", "#ff4081": "Rose", "#ffffff": "Blanc" };
const EFFETS = { fixe: ["💡", "Allumées"], clignote: ["✨", "Clignotent"], respire: ["🌊", "Respirent"], eteint: ["🌑", "Éteintes"] };
const SENS = { avancer: ["⬆️", "Avancer"], reculer: ["⬇️", "Reculer"], gauche: ["↩️", "À gauche"], droite: ["↪️", "À droite"], danse: ["🕺", "Se dandiner"] };
const VITESSES = { lente: ["🐢", "Lent"], normale: ["🚶", "Normal"], rapide: ["🐇", "Rapide"] };
const HAUTEURS = { haut: ["⬆️", "En haut"], milieu: ["➡️", "Au milieu"], bas: ["⬇️", "En bas"], remue: ["🔁", "S'agitent"] };
const REGARDS = { haut: ["⬆️", "En haut"], droit: ["➡️", "Tout droit"], bas: ["⬇️", "En bas"], remue: ["🔁", "Dit oui"] };

const tuiles = (cle, options) => ({ type: "tuiles", cle, options });
const curseur = (cle, min, max, pas, unite) => ({ type: "curseur", cle, min, max, pas, unite });
const tourne = (b) => b.sens === "gauche" || b.sens === "droite";
const enBoucle = (b) => b.position === "remue" || b.sens === "danse";
const secondes = (n) => `${String(n).replace(".", ",")} seconde${n >= 2 ? "s" : ""}`;

// c : assez foncé pour que le texte blanc se lise.
const SORTES = {
  visage: { i: "😀", nom: "Visage", c: "#7a43c9", depart: { visage: "happiness" }, dit: (b) => VISAGES[b.visage], reglages: () => [{ type: "visages" }] },
  parler: { i: "💬", nom: "Parler", c: "#1b7f4b", depart: { texte: "Coucou !" }, dit: (b) => `« ${b.texte} »`, reglages: () => [{ type: "texte", max: 400 }] },
  ecrire: { i: "✏️", nom: "Écrire", c: "#0a7a80", depart: { texte: "Salut", secondes: 3 }, dit: (b) => b.texte,
    reglages: () => [{ type: "texte", max: 200 }, curseur("secondes", 1, 15, 1, secondes)] },
  lumieres: { i: "💡", nom: "Lumières", c: "#a85a00", depart: { mode: "fixe", couleur: "#2962ff" }, dit: (b) => EFFETS[b.mode][1],
    reglages: (b) => [tuiles("mode", EFFETS), ...(b.mode === "eteint" ? [] : [{ type: "couleurs" }])] },
  tete: { i: "🙂", nom: "Tête", c: "#1f62b8", depart: { position: "haut" }, dit: (b) => (enBoucle(b) ? "Tête : dit oui" : `Tête : ${REGARDS[b.position][1].toLowerCase()}`), reglages: () => [tuiles("position", REGARDS)] },
  bras: { i: "💪", nom: "Bras", c: "#1f62b8", depart: { position: "haut" }, dit: (b) => (enBoucle(b) ? "Bras : s'agitent" : `Bras : ${HAUTEURS[b.position][1].toLowerCase()}`), reglages: () => [tuiles("position", HAUTEURS)] },
  roues: { i: "🚗", nom: "Rouler", c: "#c0304f", depart: { sens: "avancer", valeur: 10, vitesse: "normale" },
    dit: (b) => (b.sens === "danse" ? "Se dandine" : `${SENS[b.sens][1]}, ${tourne(b) ? tour(b.valeur) : `${b.valeur} cm`}`),
    reglages: (b) => [tuiles("sens", SENS), ...(b.sens === "danse" ? [] : [tourne(b) ? curseur("valeur", 45, 720, 45, tour) : curseur("valeur", 1, 50, 1, (n) => `${n} cm`)]), tuiles("vitesse", VITESSES)] },
  animation: { i: "🎬", nom: "Spectacle", c: "#7a43c9", depart: { animation: "dance" }, dit: (b) => ANIMATIONS[b.animation][1], reglages: () => Object.entries(SPECTACLES).flatMap(([titre, o]) => [{ type: "titre", titre }, tuiles("animation", o)]) },
  attendre: { i: "⏳", nom: "Attendre", c: "#54647a", depart: { secondes: 1 }, dit: (b) => secondes(b.secondes), reglages: () => [curseur("secondes", 0.5, 15, 0.5, secondes)] },
  sortir_socle: { i: "🚪", nom: "Sortir du socle", c: "#54647a", depart: {}, reglages: () => [] },
  retour_socle: { i: "🏠", nom: "Rentrer au socle", c: "#54647a", depart: {}, reglages: () => [] },
};
function tour(d) { return { 90: "un quart de tour", 180: "un demi-tour", 360: "un tour", 720: "deux tours" }[d] || `${d}°`; }

// Ces briques prennent tout Cozmo : elles restent seules dans leur étape.
const seule = (sorte) => sorte === "animation" || sorte.endsWith("_socle");

// etapes : une liste d'étapes ; dans chacune, les briques jouées en même temps.
let scene = null, etapes = [], fois = 1, ancien = "", garde = "", ouverte = null, onglet = "";
const aplatir = (liste) => liste.flatMap((e) => e.map((b, i) => ({ ...b, ensemble: i < e.length - 1 })));
function empiler(briques) {
  const liste = [[]];
  for (const { ensemble, ...b } of structuredClone(briques)) { liste.at(-1).push(b); if (!ensemble) liste.push([]); }
  return liste.filter((e) => e.length);
}
const etapeDe = (b) => etapes.find((e) => e.includes(b));

async function appeler(chemin, corps) {
  const r = await fetch(API + chemin, corps && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corps) });
  const rep = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(rep.error || "l'application Cozmo ne répond pas");
  return rep;
}
const phrase = (e) => e.message.charAt(0).toUpperCase() + e.message.slice(1) + ".";
const dire = (t) => { $("message").textContent = t; };
const contenu = () => ({ nom: $("nom").value.trim(), fois, briques: aplatir(etapes) });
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

// Les briques sont dessinées par famille : « data-n » garde leur place dans le numéro.
const montrer = (positions) => {
  let premiere = null;
  for (const e of $("pile").querySelectorAll(".brique")) {
    const joue = positions.includes(Number(e.dataset.n));
    e.classList.toggle("joue", joue);
    if (joue) premiere ??= e;
  }
  premiere?.scrollIntoView({ block: "nearest" });
};
const regarder = (n, suivre) => scene?.jouer(structuredClone(n), suivre ? montrer : undefined);
// Chaque réglage se voit tout de suite, avec ce qui joue en même temps.
function essai(b) {
  if (!scene) return;
  scene.arreter(); montrer([]);
  const e = etapeDe(b);
  if (b.sorte !== "lumieres" && (e?.length > 1 || enBoucle(b))) return regarder({ briques: aplatir([e]), fois: 1 });
  if (b.sorte === "sortir_socle") scene.remettre(true);
  else if (b.sorte === "retour_socle") { scene.remettre(false); scene.z = 14; scene.x = 6; } else if (scene.auSocle) scene.remettre(false);
  scene.ecran.texte = null;
  scene.regarderDe(b.sorte === "lumieres" ? "dos" : "face");  // ses lumières sont dans son dos
  scene.brique({ ...b }).catch(() => {});
}
async function jouerPourDeVrai(n, suivre) {
  try {
    await appeler("numeros/essayer", { nom: n.nom, fois: n.fois, briques: n.briques });
    dire("Regarde Cozmo !"); regarder(n, suivre);
  } catch (e) { dire(phrase(e)); }
}

// --- Réglages d'une brique ---

function reglage(b, r) {
  const changer = (cle, v, redessiner = true) => { b[cle] = v; if (redessiner) { dessiner(); regler(b); } essai(b); };
  if (r.type === "titre") return creer("h3", "", r.titre);
  if (r.type === "tuiles" || r.type === "visages") {
    const d = creer("div", "choix"), cle = r.cle || "visage";
    for (const [v, o] of Object.entries(r.options || VISAGES)) {
      const t = creer("button");
      t.setAttribute("aria-pressed", b[cle] === v);
      if (r.options) t.append(creer("b", "", o[0]), creer("span", "", o[1]));
      else t.append(...(scene ? [vignette(scene.visages, v)] : []), creer("span", "", o));
      t.addEventListener("click", () => {
        if (cle === "sens" && v !== "danse" && (b.sens === "danse" || tourne(b) !== tourne({ sens: v }))) b.valeur = tourne({ sens: v }) ? 90 : 10;
        changer(cle, v);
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
  const e = $("pile").querySelector(".choisie span"), s = SORTES[b.sorte];
  if (e) e.textContent = s.dit ? s.dit(b) : s.nom;
}

// --- Le tiroir du bas ---

function tiroir(titre, ...contenu) {
  $("tiroir").hidden = !titre; document.body.classList.toggle("ouvert", !!titre);
  $("tiroir-titre").textContent = titre || ""; $("tiroir-corps").replaceChildren(...contenu);
}
function fermer() { ouverte = null; tiroir(); dessiner(); }

// Choisir une brique : pour une nouvelle étape, ou à jouer en même temps qu'une étape.
function choisir(etape) {
  ouverte = null; dessiner();
  const p = creer("div", "palette");
  for (const [sorte, s] of Object.entries(SORTES)) {
    const t = creer("button");
    t.style.setProperty("--c", s.c); t.append(creer("i", "", s.i), s.nom);
    t.disabled = !!etape && seule(sorte);
    t.addEventListener("click", () => {
      const neuve = { sorte, ...s.depart };
      if (etape) etape.push(neuve); else etapes.push([neuve]);
      dire(""); montrerBrique(neuve);
    });
    p.append(t);
  }
  tiroir(etape ? "Et en même temps ?" : "Que fait Cozmo ensuite ?", p, ...(etape ? [creer("p", "note", "Spectacle et socle se jouent seuls, dans leur propre étape.")] : []));
  $("tiroir-corps").scrollTop = 0;
}
function montrerBrique(b) {
  ouverte = b; dessiner(); regler(b); $("tiroir-corps").scrollTop = 0; essai(b);
  $("pile").querySelector(".choisie")?.scrollIntoView({ block: "nearest" });
}
function regler(b) {
  const s = SORTES[b.sorte], e = etapeDe(b), i = etapes.indexOf(e), outils = creer("div", "outils");
  const outil = (texte, action) => { const t = creer("button", "", texte); t.addEventListener("click", action); outils.append(t); };
  if (e.length > 1) outil("✂️ Jouer après", () => { e.splice(e.indexOf(b), 1); etapes.splice(i + 1, 0, [b]); montrerBrique(b); });
  else if (i > 0 && !seule(b.sorte) && !seule(etapes[i - 1][0].sorte)) outil("🔗 Avec l'étape d'avant", () => { etapes.splice(i, 1); etapes[i - 1].push(b); montrerBrique(b); });
  outil("📄 Copier", () => { const c = structuredClone(b); if (seule(b.sorte) || e.length === 1) etapes.splice(i + 1, 0, [c]); else e.splice(e.indexOf(b) + 1, 0, c); montrerBrique(c); });
  outil("🗑️ Enlever", () => { e.splice(e.indexOf(b), 1); etapes = etapes.filter((x) => x.length); fermer(); });
  $("tiroir-corps").style.setProperty("--c", s.c);
  const notes = enBoucle(b) ? [creer("p", "note", "Il continue tant que le reste de l'étape joue.")] : [];
  const corps = $("tiroir-corps"), haut = corps.scrollTop;
  tiroir(`${s.i} ${s.nom}`, ...s.reglages(b).map((r) => reglage(b, r)), ...notes, outils);
  corps.scrollTop = haut;
}

// --- La pile d'étapes ---

function attraper(poignee, li, e) {
  poignee.addEventListener("pointerdown", (ev) => {
    ev.preventDefault();
    poignee.setPointerCapture(ev.pointerId);
    li.classList.add("prise");
    const bouger = (m) => {
      const i = etapes.indexOf(e), tous = [...$("pile").children];
      const milieu = (k) => { const c = tous[k].getBoundingClientRect(); return c.top + c.height / 2; };
      const j = i > 0 && m.clientY < milieu(i - 1) ? i - 1 : i < tous.length - 1 && m.clientY > milieu(i + 1) ? i + 1 : i;
      if (j === i) return;
      // On déplace les étapes voisines, jamais celle qu'on tient : le doigt ne la lâche pas.
      [etapes[i], etapes[j]] = [etapes[j], etapes[i]];
      if (j < i) li.after(tous[j]); else li.before(tous[j]);
    };
    const lacher = () => { poignee.removeEventListener("pointermove", bouger); dessiner(); };
    poignee.addEventListener("pointermove", bouger);
    poignee.addEventListener("pointerup", lacher, { once: true });
    poignee.addEventListener("pointercancel", lacher, { once: true });
  });
  poignee.addEventListener("keydown", (ev) => {
    const pas = { ArrowUp: -1, ArrowDown: 1 }[ev.key], i = etapes.indexOf(e);
    if (!pas || !etapes[i + pas]) return;
    ev.preventDefault();
    [etapes[i], etapes[i + pas]] = [etapes[i + pas], etapes[i]];
    dessiner(); $("pile").querySelectorAll(".poignee")[i + pas].focus();
  });
}

function dessinerBrique(b, n) {
  const s = SORTES[b.sorte], t = creer("button", "brique" + (b === ouverte ? " choisie" : ""));
  t.style.setProperty("--c", s.c); t.dataset.n = n;
  t.append(b.sorte === "visage" && scene ? vignette(scene.visages, b.visage) : creer("i", "", b.sorte === "animation" ? ANIMATIONS[b.animation][0] : s.i),
    creer("span", "", s.dit ? s.dit(b) : s.nom));
  if (b.sorte === "lumieres" && b.mode !== "eteint") { const p = creer("div", "pastille"); p.style.background = b.couleur; t.append(p); }
  t.addEventListener("click", () => (b === ouverte ? fermer() : montrerBrique(b)));
  return t;
}
function dessiner() {
  let n = 0;
  $("pile").replaceChildren(...etapes.map((e, i) => {
    const li = creer("li", "etape"), poignee = creer("button", "poignee"), pistes = creer("div", "pistes"), familles = new Map();
    poignee.append(creer("b", "", String(i + 1)), creer("span", "", "⠿"));
    poignee.setAttribute("aria-label", `Déplacer l'étape ${i + 1}`);
    // Une famille par ligne : dans une ligne, l'une après l'autre ; entre les lignes, en même temps.
    for (const b of e) {
      if (!familles.has(b.sorte)) familles.set(b.sorte, creer("div", "piste"));
      const p = familles.get(b.sorte);
      p.append(dessinerBrique(b, n++));
      p.classList.toggle("suite", p.children.length > 1);
    }
    pistes.append(...familles.values());
    if (!seule(e[0].sorte)) {
      const avec = creer("button", "avec", "+ en même temps");
      avec.addEventListener("click", () => choisir(e));
      pistes.append(avec);
    }
    attraper(poignee, li, e);
    li.append(poignee, pistes);
    return li;
  }));
  $("fois").textContent = `${fois} fois`;
  $("moins").disabled = fois <= 1; $("plus").disabled = fois >= 10;
}

// --- Les deux vues ---

function vue(edition) {
  for (const [id, voir] of [["vue-liste", !edition], ["titre", !edition], ["vue-edition", edition], ["lecture", edition], ["nommer", edition]]) $(id).hidden = !voir;
  tiroir(); dire(""); scene?.arreter(); scene?.remettre(false); scrollTo(0, 0);
}
function ouvrir(n, modele) {
  ancien = n && !modele ? n.nom : ""; fois = n ? n.fois : 1; etapes = n ? empiler(n.briques) : []; ouverte = null;
  $("nom").value = n ? n.nom : "";
  $("jeter").hidden = !ancien;
  garde = JSON.stringify(contenu());
  dessiner(); vue(true);
  if (!n) choisir();
}
async function lister() {
  vue(false);
  try {
    const { numeros, modeles = [] } = await appeler("numeros");
    const voirListe = (choix) => {
      onglet = choix;
      $("onglet-idees").setAttribute("aria-pressed", choix === "idees"); $("onglet-miens").setAttribute("aria-pressed", choix === "miens");
      $("liste").replaceChildren(...(choix === "idees" ? modeles : numeros).map((n) => ligne(n, choix === "idees")));
      if (!$("liste").children.length) $("liste").append(creer("p", "note", "Rien ici pour l'instant. Invente un numéro, ou change une idée et garde-la."));
    };
    $("onglet-idees").onclick = () => voirListe("idees"); $("onglet-miens").onclick = () => voirListe("miens");
    voirListe(onglet || (numeros.length ? "miens" : "idees"));
  } catch (e) { dire(phrase(e)); }
}
function ligne(n, modele) {
  const li = creer("li"), voir = creer("button", "voir"), vrai = creer("button", "gros bleu rond", "🤖"), changer = creer("button", "gros rond", "✏️");
  const b = n.briques[0];
  voir.append(creer("i", "", n.icone || (b.sorte === "animation" ? ANIMATIONS[b.animation][0] : SORTES[b.sorte].i)), creer("span", "", n.nom));
  voir.title = "Regarder"; vrai.setAttribute("aria-label", `Jouer ${n.nom} en vrai`); changer.setAttribute("aria-label", `Changer ${n.nom}`);
  changer.style.background = "#54647a";
  voir.addEventListener("click", () => { dire(""); regarder(n); });
  vrai.addEventListener("click", () => jouerPourDeVrai(n));
  changer.addEventListener("click", () => ouvrir(n, modele));
  li.append(voir, vrai, changer);
  return li;
}

$("ajouter").addEventListener("click", () => choisir());
$("fermer").addEventListener("click", fermer);
$("nouveau").addEventListener("click", () => ouvrir(null));
$("moins").addEventListener("click", () => { fois--; dessiner(); });
$("plus").addEventListener("click", () => { fois++; dessiner(); });
$("regarder").addEventListener("click", () => (etapes.length ? regarder(contenu(), true) : dire("Ajoute d'abord une étape.")));
$("vrai").addEventListener("click", () => jouerPourDeVrai(contenu(), true));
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
  $("scene").prepend(creer("p", "panne", "Le Cozmo en 3D ne marche pas sur cet écran. Tu peux quand même empiler des briques."));
}
await lister();
rafraichir(); setInterval(rafraichir, 3000);
