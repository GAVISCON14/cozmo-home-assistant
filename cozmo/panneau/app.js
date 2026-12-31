// Chemins relatifs : le panneau est servi derrière l'adresse interne de Home Assistant.
import { ANIMATIONS, SPECTACLES, VISAGES, decoder, vignette } from "./catalogue.js";

const API = "../v1/";
const $ = (id) => document.getElementById(id);
const attendre = (ms) => new Promise((r) => setTimeout(r, ms));
const calme = matchMedia("(prefers-reduced-motion: reduce)").matches;
let statut = {}, visages = {}, numeros = [], joue = null;
const bases = await (await fetch("visages.json")).json();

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
  clearTimeout(fermeture); fermeture = setTimeout(() => { $("avis").hidden = true; }, texte.length < 25 && !bouton ? 1800 : 6000);
  $("avis").classList.toggle("passe", !bouton);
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
  // Un guillemet ou un « ! » ne passe jamais seul à la ligne.
  if (texte) e.textContent = texte.replace(/« /g, "«\u00a0").replace(/ ([»!?:;])/g, "\u00a0$1");
  if (balise === "button") e.type = "button";
  return e;
};
const SORTES = { numero: ["🧱", "Un numéro"], spectacle: ["🎬", "Un spectacle"], dire: ["💬", "Il parle"], maison: ["🏠", "Une automatisation"] };
const DESSINS = [[/bonjour/i, "👋"], [/danse/i, "💃"], [/blague/i, "😂"], [/pile/i, "🪙"], [/météo|temps/i, "🌤️"], [/rentre/i, "🏠"], [/sors/i, "🚪"], [/nuit|dodo/i, "🌙"], [/ça va|humeur/i, "😊"]];
const ouverts = new Set();
// Interrupteur : montre tout de suite le nouvel état, puis attend la réponse.
function inter(oui, nom, action) {
  const b = creer("button", "inter"); b.setAttribute("role", "switch"); b.setAttribute("aria-label", nom); b.setAttribute("aria-checked", oui);
  b.addEventListener("click", async () => {
    if (b.classList.contains("envoi")) return;
    const vers = b.getAttribute("aria-checked") !== "true";
    b.setAttribute("aria-checked", vers); b.classList.add("envoi");
    await action(vers); b.classList.remove("envoi");
  });
  return b;
}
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
// Le détail de ce que fait Cozmo, étape par étape.
const GESTES = { CodeLabAmazed: "Épaté", CodeLabExcited: "Excité", CodeLabWhew: "Soulagé", Shiver: "Frissonner" };
function etapes(liste) {
  const ul = creer("ul", "etapes");
  const ligne = (dessin, texte, dites = []) => {
    const li = creer("li"), i = creer("i"), t = creer("div");
    i.append(dessin); t.append(creer("span", "", texte)); for (const d of dites) t.append(creer("q", "", d));
    li.append(i, t); ul.append(li);
  };
  for (const e of liste) {
    const v = e.valeurs || [], n = v.length > 1, su = v[0] !== "…";
    if (e.sorte === "visage") {
      const z = creer("b", "tetes"); for (const x of su ? v.slice(0, 5) : []) if (bases[x]) z.append(vignette(bases, x));
      ligne("😀", su ? n ? "Il prend un de ces visages" : `Il prend le visage « ${VISAGES[v[0]] || v[0]} »` : "Il change de visage"); if (su) ul.lastChild.lastChild.append(z);
    } else if (e.sorte === "dire") ligne("💬", su ? (n ? "Il dit, au choix" : "Il dit") : "Il dit un texte qui change", su ? v : []);
    else if (e.sorte === "ecrire") ligne("🔤", su ? "Il écrit sur son écran" : "Il écrit un texte qui change", su ? v : []);
    else if (e.sorte === "lumiere") { const r = creer("b", "couleur"); r.style.background = v[0]; ligne(r, "Ses lumières changent de couleur"); }
    else if (e.sorte === "bouge") ligne("🤖", "Il bouge " + v.map((x) => ({ tête: "la tête", bras: "le bras", roues: "les roues" })[x]).join(" et "));
    else if (e.sorte === "spectacle") ligne(ANIMATIONS[v[0]]?.[0] || "🎬", `Spectacle « ${ANIMATIONS[v[0]]?.[1] || GESTES[v[0]] || v[0]} », quand il est par terre`);
    else if (e.sorte === "numero") ligne("🧱", `Numéro « ${v[0]} », de l'Atelier`);
    else if (e.sorte === "retour_socle") ligne("🏠", "Il rentre sur son socle");
    else if (e.sorte === "sortir_socle") ligne("🚪", "Il sort de son socle");
    else if (e.sorte === "maison") ligne("🏡", "Sans Cozmo : " + v.join(", "));
    else ligne("⚙️", "Autre réglage de Cozmo");
  }
  if (!liste.length) ul.append(creer("li", "vide", "Je n'arrive pas à lire le détail. Regarde dans Home Assistant."));
  return ul;
}
function deplier(cle, titre, contenu) {
  const d = creer("details"), s = creer("summary", "", titre); d.append(s, ...contenu); d.open = ouverts.has(cle);
  d.addEventListener("toggle", () => (d.open ? ouverts.add(cle) : ouverts.delete(cle)));
  return d;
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
    if (p.fait?.length) li.append(deplier("p" + p.phrases[0], "Ce qu'il fait", [etapes(p.fait)]));
  }
  if (!maison.phrases.length) zone.append(creer("li", "vide", "Pas encore de phrase."));
  const autour = $("liste-reactions"); autour.replaceChildren();
  for (const r of maison.reactions) {
    const dit = !r.active ? "Automatisation coupée dans Home Assistant" : r.cozmo ? "Cozmo réagit" : "Cozmo ne réagit pas, le reste continue";
    const li = carte(autour, "🏠", [r.nom], dit, r.description, r.active && r.cozmo ? "" : "coupee");
    const couper = (evenement) => (actif) => appeler("reactions", { id: r.id, evenement, actif }).then(() => chargerPhrases(true), (e) => { avis(enPhrase(e)); return chargerPhrases(); });
    if (r.id) li.append(inter(r.cozmo, `Cozmo réagit à « ${r.nom} »`, couper()));
    const ul = creer("ul", "evenements"), actifs = r.quand.filter((q) => q.actif).length, n = r.quand.length;
    const nombre = actifs < n ? `${actifs} événement${actifs > 1 ? "s" : ""} sur ${n}` : `${n} événement${n > 1 ? "s" : ""}`;
    // S'il fait toujours la même chose, le détail n'est écrit qu'une fois.
    const pareil = new Set(r.quand.map((q) => JSON.stringify(q.cas))).size === 1;
    for (const q of r.quand) {
      const l = creer("li", q.actif ? "" : "coupee"), un = q.cas.length === 1;
      const ecrit = un && q.cas[0].fait.find((e) => e.sorte === "ecrire")?.valeurs[0];
      if (pareil) l.append(creer("span", "", q.nom));
      else {
        const d = deplier(r.id + q.nom, q.nom, q.cas.flatMap((c) => [...(un ? [] : [creer("p", "cas", c.nom)]), etapes(c.fait)]));
        const petit = ecrit ? `« ${ecrit} »` : un ? "" : `${q.cas.length} cas`;
        if (petit) d.firstChild.append(creer("small", "", petit));
        l.append(d);
      }
      if (r.id && r.seul && n > 1) l.append(inter(q.actif, `Cozmo réagit : ${q.nom}`, couper(q.nom)));
      ul.append(l);
    }
    if (!r.seul && n > 1) ul.append(creer("li", "note", "Cette automatisation fait aussi autre chose : Cozmo se coupe pour tous ses événements à la fois."));
    const dedans = [ul];
    if (pareil) dedans.push(...r.quand[0].cas.flatMap((c) => [creer("p", "cas", c.nom || "Ce qu'il fait"), etapes(c.fait)]));
    const d = deplier(r.id || r.nom, n > 1 ? nombre : "Ce qu'il fait", dedans);
    li.append(d);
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

// --- Réglages de la veille ---

const PAGES = { heure: ["🕐", "L'heure"], date: ["📅", "La date"], meteo: ["🌤️", "La météo"], temperature: ["🌡️", "Une température"], yeux: ["👀", "Ses yeux entre deux"] };
let veille = null, tourVeille = 0, frappe = null;

const cocher = (liste, x) => (liste.includes(x) ? liste.filter((y) => y !== x) : [...liste, x]);
// Une grille de petits films à cocher : ses humeurs, ou ses mouvements.
function grilleVeille(id, un, debut) {
  const zone = $(id), choisis = veille.reglages[id];
  if (!zone.children.length) {
    for (const h of veille[id]) {
      const li = creer("li"), b = creer("button", "choix"), im = creer("img"), va = creer("button", "va", "▶ Essayer");
      im.src = `humeurs/${debut}${h.id}.gif`; im.alt = ""; im.loading = "lazy"; im.width = 256; im.height = debut ? 176 : 128;
      b.append(im, creer("span", "", h.nom)); b.dataset.id = h.id;
      b.addEventListener("click", () => reglerVeille({ [id]: cocher(veille.reglages[id], h.id) }));
      va.setAttribute("aria-label", `Essayer « ${h.nom} » sur Cozmo`);
      va.addEventListener("click", () => appuyer(va, () => appeler("veille/essayer", { [un]: h.id })));
      li.append(b, va); zone.append(li);
    }
  }
  for (const b of zone.querySelectorAll(".choix")) b.setAttribute("aria-pressed", choisis.includes(b.dataset.id));
}
function dessinerHumeurs() {
  const r = veille.reglages;
  grilleVeille("humeurs", "humeur", "");
  grilleVeille("mouvements", "mouvement", "m_");
  $("reglages-bouge").hidden = !r.bouge;
  for (const b of $("rythme-gestes").children) b.setAttribute("aria-pressed", b.dataset.r === r.rythme_gestes);
  $("nombre-mouvements").textContent = `${r.mouvements.length} sur ${veille.mouvements.length}`;
  $("tous").hidden = r.mouvements.length === veille.mouvements.length;
  $("moteurs").replaceChildren();
  for (const [id, dessin, nom] of [["tete", "🤖", "Sa tête"], ["bras", "💪", "Son bras"]]) {
    const li = creer("li"), t = creer("div", "texte"); t.append(creer("b", "", nom));
    li.append(creer("i", "", dessin), t, inter(r.moteurs.includes(id), nom, () => reglerVeille({ moteurs: cocher(r.moteurs, id) }))); $("moteurs").append(li);
  }
  $("nombre-humeurs").textContent = `${r.humeurs.length} sur ${veille.humeurs.length}`;
  $("toutes").hidden = r.humeurs.length === veille.humeurs.length;

  $("reglages-parole").hidden = !r.parle;
  for (const b of $("parole").children) b.setAttribute("aria-pressed", b.dataset.p === r.parole);
  const dites = $("paroles"); dites.replaceChildren();
  const ligne = (zone, texte, mienne) => {
    const li = creer("li"), oui = !r.muettes.includes(texte);
    li.append(creer("span", oui ? "" : "pale", texte));
    if (mienne) {
      const x = creer("button", "jeter", "🗑️"); x.setAttribute("aria-label", `Supprimer « ${texte} »`);
      x.addEventListener("click", () => reglerVeille({ miennes: r.miennes.filter((y) => y !== texte) })); li.append(x);
    }
    li.append(inter(oui, `Dire « ${texte} »`, () => reglerVeille({ muettes: cocher(r.muettes, texte) }))); zone.append(li);
  };
  const groupe = (dites, titre, textes, mienne) => {
    const li = creer("li"), ul = creer("ul"); li.append(creer("b", "", titre), ul); dites.append(li);
    for (const t of textes) ligne(ul, t, mienne);
  };
  if (r.miennes.length) groupe(dites, "Mes phrases, pour toutes ses humeurs", r.miennes, true);
  // Seulement les phrases des humeurs cochées.
  const choisies = veille.humeurs.filter((h) => r.humeurs.includes(h.id)), toutes = choisies.flatMap((h) => h.phrases);
  const li = creer("li"), ul = creer("ul", "cartes");
  for (const h of choisies) groupe(ul, h.nom, h.phrases);
  li.append(deplier("paroles", `Ses phrases à lui : ${toutes.filter((t) => !r.muettes.includes(t)).length} sur ${toutes.length}`, [ul])); dites.append(li);
}
async function reglerVeille(champs) {
  try {
    Object.assign(veille, await appeler("veille", champs));
    avis("C'est enregistré.");
  } catch (e) { avis(enPhrase(e)); }
  dessinerVeille();
}
function dessinerApercu() {
  if (!veille || $("veille").hidden) return;
  const pages = veille.reglages.pages.filter((p) => p === "yeux" || veille.apercu[p]), page = pages[tourVeille % (pages.length || 1)] || "yeux";
  const x = $("apercu").getContext("2d"), im = page === "yeux" ? visages.neutral : decoder(veille.apercu[page]);
  x.fillStyle = "#050a10"; x.fillRect(0, 0, 512, 256); x.imageSmoothingEnabled = false;
  if (im) x.drawImage(im, 0, 0, 512, 256);
  x.fillStyle = "rgba(5,10,16,.55)"; for (let y = 4; y < 256; y += 8) x.fillRect(0, y, 512, 4);
  $("page-apercu").textContent = PAGES[page].join(" ");
}
setInterval(() => { tourVeille++; dessinerApercu(); }, 2500);
const choixEntite = (cle) => {
  const s = creer("select"); s.setAttribute("aria-label", PAGES[cle][1]);
  const actuel = veille.reglages[cle], liste = veille.choix[cle];
  s.append(new Option("Choisir…", ""));
  for (const e of liste) s.append(new Option(e.nom, e.id));
  if (actuel && !liste.some((e) => e.id === actuel)) s.append(new Option(actuel, actuel));
  s.value = actuel;
  s.addEventListener("change", () => reglerVeille({ [cle]: s.value }));
  return s;
};
function dessinerVeille() {
  const r = veille.reglages;
  document.querySelectorAll("[data-inter]").forEach((z) => {
    const cle = z.dataset.inter;
    z.replaceChildren(inter(r[cle], cle === "active" ? "Écran de veille" : cle === "parle" ? "Il parle quand il s'ennuie" : cle === "bouge" ? "Il bouge un peu" : "Il s'ennuie", (v) => reglerVeille({ [cle]: v })));
  });
  $("reglages-veille").hidden = !r.active; $("reglages-ennui").hidden = !r.ennui;
  $("pages-veille").replaceChildren();
  for (const [id, [dessin, nom]] of Object.entries(PAGES)) {
    const oui = r.pages.includes(id), li = creer("li"), t = creer("div", "texte");
    t.append(creer("b", "", nom));
    if (oui && (id === "meteo" || id === "temperature")) {
      t.append(choixEntite(id));
      if (!r[id]) t.append(creer("small", "", "Choisis d'où vient la mesure."));
      else if (!veille.apercu[id]) t.append(creer("small", "", "Pas de mesure pour l'instant : cet écran est sauté."));
    }
    if (oui && id === "temperature") {
      const c = creer("input"); c.maxLength = 14; c.value = r.piece; c.placeholder = "Nom de la pièce"; c.setAttribute("aria-label", "Nom de la pièce");
      c.addEventListener("change", () => reglerVeille({ piece: c.value })); t.append(c);
    }
    li.append(creer("i", "", dessin), t, inter(oui, nom, (v) => reglerVeille({ pages: v ? [...r.pages, id] : r.pages.filter((p) => p !== id) })));
    $("pages-veille").append(li);
  }
  $("minutes").value = r.minutes; $("tete").value = r.tete; direVeille();
  for (const b of $("rythme").children) b.setAttribute("aria-pressed", b.dataset.r === r.rythme);
  dessinerHumeurs();
  $("nuit0").value = r.nuit[0]; $("nuit1").value = r.nuit[1];
  dessinerApercu();
}
function direVeille() {
  const m = Number($("minutes").value), t = Number($("tete").value);
  $("dit-minutes").textContent = `${m} minute${m > 1 ? "s" : ""}`;
  $("dit-tete").textContent = t < 4 ? "basse" : t < 14 ? "droite" : t < 26 ? "un peu relevée" : "haute";
}
for (const id of ["minutes", "tete"]) {
  $(id).addEventListener("input", direVeille);
  $(id).addEventListener("change", () => { clearTimeout(frappe); frappe = setTimeout(() => reglerVeille({ [id]: Number($(id).value) }), 300); });
}
for (const [id, nom] of [["souvent", "Souvent"], ["normal", "Parfois"], ["rare", "Rarement"]]) {
  const b = creer("button", "", nom); b.dataset.r = id; b.addEventListener("click", () => reglerVeille({ rythme: id })); $("rythme").append(b);
}
for (const [id, nom] of [["parfois", "De temps en temps"], ["toujours", "À chaque fois"]]) {
  const b = creer("button", "", nom); b.dataset.p = id; b.addEventListener("click", () => reglerVeille({ parole: id })); $("parole").append(b);
}
for (const [id, nom] of [["souvent", "Souvent"], ["normal", "Parfois"], ["rare", "Rarement"]]) {
  const b = creer("button", "", nom); b.dataset.r = id; b.addEventListener("click", () => reglerVeille({ rythme_gestes: id })); $("rythme-gestes").append(b);
}
$("tous").addEventListener("click", () => reglerVeille({ mouvements: veille.mouvements.map((x) => x.id) }));
$("toutes").addEventListener("click", () => {
  reglerVeille({ humeurs: veille.humeurs.map((x) => x.id) });
});
$("ma-parole").addEventListener("submit", async (e) => {
  e.preventDefault();
  const t = $("mienne").value.trim(); if (!t) return;
  await reglerVeille({ miennes: [...veille.reglages.miennes, t] });
  if (veille.reglages.miennes.includes(t.replace(/\s+/g, " "))) $("mienne").value = "";
});
for (const id of ["nuit0", "nuit1"]) {
  for (let h = 0; h < 24; h++) $(id).append(new Option(`${h} h`, h));
  $(id).addEventListener("change", () => reglerVeille({ nuit: [Number($("nuit0").value), Number($("nuit1").value)] }));
}
$("montrer").addEventListener("click", (e) => appuyer(e.currentTarget, () => appeler("veille/essayer", {})));
async function chargerVeille() {
  try { veille = await appeler("veille"); dessinerVeille(); } catch (e) { avis(enPhrase(e)); }
}
// Sa bouche : trois choix, un seul à la fois.
function dessinerBouche() {
  if (!$("bouche").children.length) {
    for (const [id, nom] of [["parle", "Quand il parle"], ["toujours", "Tout le temps"], ["jamais", "Jamais"]]) {
      const li = creer("li"), b = creer("button", "choix"), im = creer("img");
      im.src = `humeurs/bouche_${id}.gif`; im.alt = ""; im.width = 256; im.height = 128; b.dataset.bouche = id; b.append(im, creer("span", "", nom));
      b.addEventListener("click", async () => {
        try { veille = await appeler("veille", { bouche: id }); avis("C'est enregistré."); } catch (e) { avis(enPhrase(e)); }
        dessinerBouche();
      });
      li.append(b); $("bouche").append(li);
    }
  }
  for (const b of $("bouche").querySelectorAll("button")) b.setAttribute("aria-pressed", b.dataset.bouche === veille?.reglages.bouche);
}
async function chargerBouche() {
  try { veille = await appeler("veille"); } catch (e) { avis(enPhrase(e)); }
  dessinerBouche();
}
$("vers-veille").addEventListener("click", (e) => { e.preventDefault(); vue("veille"); });
$("quitter-veille").addEventListener("click", () => vue("jouer"));

// --- Onglets ---

const VUES = ["jouer", "visages", "parler", "phrases", "veille", "conduire"];
function vue(nom) {
  for (const v of VUES) $(v).hidden = v !== nom;
  for (const b of $("onglets").children) b.setAttribute("aria-pressed", b.dataset.vue === (nom === "veille" ? "jouer" : nom));
  scrollTo(0, 0);
  if (nom === "phrases") chargerPhrases();
  if (nom === "veille") chargerVeille();
  if (nom === "parler") chargerBouche();
}
for (const b of $("onglets").children) b.addEventListener("click", () => vue(b.dataset.vue));
vue(["#phrases", "#veille"].includes(location.hash) ? location.hash.slice(1) : "jouer");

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

visages = Object.fromEntries(Object.entries(bases).map(([n, b]) => [n, decoder(b)]));
for (const [nom, titre] of Object.entries(VISAGES)) {
  icone($("grille-visages"), vignette(bases, nom), titre, (b) => appuyer(b, async () => { await commande("face", { expression: nom }); statut.face = nom; choisirVisage(nom); })).dataset.nom = nom;
}
dessinerYeux();
rafraichir();
(async function suivre() { for (;;) { await attendre(joue ? 700 : 2500); await rafraichir(); } })();
appeler("numeros").then((r) => { numeros = [...r.numeros, ...(r.modeles || [])]; }).catch(() => {});
