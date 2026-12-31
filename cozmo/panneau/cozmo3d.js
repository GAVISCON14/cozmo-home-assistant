// Un Cozmo virtuel : il joue les mêmes briques que le vrai, à peu près aux mêmes vitesses.
import * as THREE from "./three.module.min.js";

const VITESSES = { lente: 4, normale: 8, rapide: 14 };           // cm par seconde
const TETES = { bas: -20, droit: 5, haut: 40 };
const BRAS = { bas: 3.2, milieu: 6, haut: 9.2 };                  // hauteur des fourches, en cm
const LARGEUR_CHENILLES = 6.2;
const calme = matchMedia("(prefers-reduced-motion: reduce)").matches;
const doux = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
const rad = THREE.MathUtils.degToRad;

// Spectacles dessinés simplement : son visage, son cri, son geste.
const IMITATIONS = {
  chat: ["happiness", "Miaou !", "penche"], chien: ["excitement", "Ouaf !", "saute"], canard: ["surprise", "Coin coin !", "penche"], poule: ["confusion", "Cot cot !", "hoche"],
  coq: ["amazement", "Cocorico !", "hoche"], vache: ["boredom", "Meuh !", "hoche"], mouton: ["neutral", "Bêê !", "tremble"], grenouille: ["surprise", "Croa !", "saute"],
  elephant: ["happiness", "Pouêt !", "bras"], tigre: ["anger", "Grrr !", "bondit"], serpent: ["suspicion", "Ssss !", "tremble"], pompier: ["excitement", "Pin-pon !", "tourne"],
  vampire: ["suspicion", "Mouahaha !", "bondit"], zombie: ["tiredness", "Rrrh...", "bras"], goule: ["fury", "Bouh !", "bondit"], fete: ["excitement", "Youpi !", "saute"],
  orchestre: ["happiness", "La la la !", "bras"], youhou: ["excitement", "Youhou !", "tourne"], bavard: ["happiness", "Bla bla bla !", "hoche"], oui: ["happiness", "Oui !", "hoche"],
  non: ["annoyance", "Non !", "non"], sais_pas: ["confusion", "Euh...", "bras"], reflechir: ["skepticism", "Hmm...", "penche"], etonne: ["amazement", "Oh !", "saute"],
  peur: ["fear", "Aaah !", "tremble"], beurk: ["disgust", "Beurk !", "non"], enerve: ["fury", "Grrr !", "bras"], perdu: ["sadness", "Oh non...", "baisse"],
  eternuer: ["surprise", "Atchoum !", "saute"], hoquet: ["embarrassment", "Hic !", "saute"], tournis: ["confusion", "Oh là là...", "penche"],
};

export class Arret extends Error {}

// --- L'écran : mêmes images que le robot, une ligne sur deux ---

class Ecran {
  constructor(visages) {
    this.toile = Object.assign(document.createElement("canvas"), { width: 256, height: 128 });
    this.ctx = this.toile.getContext("2d");
    this.texture = new THREE.CanvasTexture(this.toile);
    this.texture.colorSpace = THREE.SRGBColorSpace;
    this.images = Object.fromEntries(Object.entries(visages).map(([n, b]) => [n, Ecran.decoder(b)]));
    this.nom = "neutral"; this.suivant = null; this.change = -9;
    this.regard = [0, 0]; this.vise = [0, 0]; this.regardA = 1; this.cligneA = 2; this.cligne = -9;
    this.texte = null; this.parle = false;
  }
  static decoder(base) {
    const o = Uint8Array.from(atob(base), (c) => c.charCodeAt(0));
    const t = Object.assign(document.createElement("canvas"), { width: 128, height: 64 }), x = t.getContext("2d");
    x.fillStyle = "#7fe6ff";
    let haut = 64, bas = 0;
    for (let i = 0; i < 8192; i++) if (o[i >> 3] & (128 >> (i & 7))) {
      const y = i >> 7; haut = Math.min(haut, y); bas = Math.max(bas, y);
      x.fillRect(i & 127, y, 1, 1);
    }
    t.milieu = (haut + bas) / 2;
    return t;
  }
  visage(nom, t) { if (this.images[nom] && nom !== this.nom) { this.suivant = nom; this.change = t; } }
  ecrire(texte, t) {
    const x = this.ctx, police = (n) => { x.font = `bold ${n * 2}px "DejaVu Sans", Verdana, sans-serif`; };
    const large = (s) => x.measureText(s).width;
    for (const n of [46, 40, 34, 30, 26, 24]) { police(n); if (large(texte) <= 244) { this.texte = { lignes: [texte], n, t }; return 0; } }
    const mots = texte.split(" ");
    for (const n of [26, 23, 20]) {
      police(n);
      for (let i = 1; i < mots.length; i++) {
        const l = [mots.slice(0, i).join(" "), mots.slice(i).join(" ")];
        if (Math.max(...l.map(large)) <= 244) { this.texte = { lignes: l, n, t }; return 0; }
      }
    }
    police(40);
    const w = large(texte);
    this.texte = { lignes: [texte], n: 40, t, w };
    return (w + 256) / 110;                                       // il défile
  }
  dessiner(t) {
    const x = this.ctx;
    x.fillStyle = "#050a10"; x.fillRect(0, 0, 256, 128);
    if (this.texte) {
      const { lignes, n, w } = this.texte;
      x.font = `bold ${n * 2}px "DejaVu Sans", Verdana, sans-serif`;
      x.fillStyle = "#7fe6ff"; x.textBaseline = "middle"; x.textAlign = w ? "left" : "center";
      lignes.forEach((l, i) => x.fillText(l, w ? 256 - (t - this.texte.t) * 110 : 128, 128 * (i + 0.5) / lignes.length + 4));
    } else {
      if (this.suivant && t - this.change > 0.14) { this.nom = this.suivant; this.suivant = null; }
      const dort = this.nom === "asleep";
      if (t > this.regardA) { this.vise = Math.random() < 0.4 ? [0, 0] : [Math.random() * 26 - 13, Math.random() * 11 - 5.5]; this.regardA = t + 0.7 + Math.random() * 2.3; }
      if (t > this.cligneA) { this.cligne = t; this.cligneA = t + 2 + Math.random() * 4; }
      for (const i of [0, 1]) this.regard[i] += ((dort || calme ? 0 : this.vise[i]) - this.regard[i]) * 0.3;
      let ouvert = Math.min(1, Math.max(0.06, Math.abs((t - this.change) / 0.14 - 1)));
      if (!dort && !calme) ouvert = Math.min(ouvert, Math.max(0.06, Math.abs((t - this.cligne) / 0.14 - 1)));
      if (this.parle) ouvert *= 1 + 0.1 * Math.sin(t * 17);
      const im = this.images[this.nom], m = im.milieu * 2;
      x.imageSmoothingEnabled = false;
      x.drawImage(im, this.regard[0] * 2, m - m * ouvert + (this.regard[1] + (dort ? 1.5 * Math.sin(t * 1.3) : 0)) * 2, 256, 128 * ouvert);
    }
    x.fillStyle = "rgba(5,10,16,.55)";
    for (let y = 2; y < 128; y += 4) x.fillRect(0, y, 256, 2);
    this.texture.needsUpdate = true;
  }
}

// --- Le corps ---

function bloc(l, h, p, r, matiere) {
  const f = new THREE.Shape(), a = l / 2 - r, b = h / 2 - r;
  f.moveTo(-a, -b - r); f.lineTo(a, -b - r); f.absarc(a, -b, r, -Math.PI / 2, 0); f.lineTo(a + r, b); f.absarc(a, b, r, 0, Math.PI / 2);
  f.lineTo(-a, b + r); f.absarc(-a, b, r, Math.PI / 2, Math.PI); f.lineTo(-a - r, -b); f.absarc(-a, -b, r, Math.PI, 1.5 * Math.PI);
  const arrondi = Math.min(r * 0.6, p / 4);
  // Le bord arrondi déborde : on réduit d'autant.
  const g = new THREE.ExtrudeGeometry(f, { depth: p - 2 * arrondi, bevelEnabled: true, bevelSize: 0, bevelThickness: arrondi, bevelSegments: 3, curveSegments: 6 });
  g.translate(0, 0, -(p - 2 * arrondi) / 2);
  const m = new THREE.Mesh(g, matiere);
  m.castShadow = m.receiveShadow = true;
  return m;
}
const matiere = (color, plus = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.55, ...plus });

function fabriquer(ecran) {
  const blanc = matiere(0xf3f4f6), gris = matiere(0x9aa3ad), noir = matiere(0x23272d, { roughness: 0.85 }), rouge = matiere(0xe23b2e);
  const robot = new THREE.Group(), pose = (m, x, y, z, parent = robot) => { m.position.set(x, y, z); parent.add(m); return m; };
  pose(bloc(4.6, 3, 7.2, 0.7, blanc), 0, 2.9, -0.3);
  pose(bloc(3.6, 0.8, 4.2, 0.35, gris), 0, 4.5, -1.7);
  const roues = [];
  for (const c of [-1, 1]) {
    const chenille = bloc(8.2, 3, 1.5, 1.45, noir);
    chenille.rotation.y = Math.PI / 2;
    pose(chenille, c * 3.1, 1.55, 0);
    for (const [z, r] of [[2.4, 1.05], [-2.4, 1.05], [0, 0.6]]) {
      const roue = new THREE.Mesh(new THREE.CylinderGeometry(r, r, 0.2, 24), blanc);
      roue.rotation.z = Math.PI / 2;
      pose(roue, c * 3.88, 1.55, z);
      const moyeu = new THREE.Mesh(new THREE.BoxGeometry(r * 1.3, 0.24, r * 0.35), rouge);
      roue.add(moyeu); roues.push([roue, r, c]);
    }
  }
  const tete = new THREE.Group();
  pose(tete, 0, 4.9, 0.9);
  pose(bloc(4.7, 4.1, 4, 0.75, blanc), 0, 1.4, 1.1, tete);
  pose(bloc(4.1, 3, 0.5, 0.5, noir), 0, 1.6, 3.05, tete);
  const vitre = new THREE.Mesh(new THREE.PlaneGeometry(3.6, 1.8 * 1.25), new THREE.MeshBasicMaterial({ map: ecran.texture, toneMapped: false }));
  pose(vitre, 0, 1.65, 3.32, tete);
  pose(bloc(1.1, 0.35, 0.3, 0.15, rouge), 0, -0.25, 3.1, tete);
  const levier = new THREE.Group();
  pose(levier, 0, 4.5, -2);
  for (const c of [-1, 1]) pose(bloc(0.45, 0.7, 7.2, 0.2, gris), c * 2.75, 0, 3.4, levier);
  const fourche = new THREE.Group();
  pose(fourche, 0, 0, 7, levier);
  pose(bloc(6, 0.8, 0.45, 0.2, rouge), 0, 0, 0, fourche);
  for (const c of [-1, 1]) pose(bloc(0.8, 2, 0.45, 0.2, gris), c * 1.7, -0.6, 0.1, fourche);
  const lampes = [0, 1, 2].map((i) => {
    const m = new THREE.Mesh(new THREE.CapsuleGeometry(0.42, 1.1, 4, 12), new THREE.MeshStandardMaterial({ color: 0x3a4148, roughness: 0.3 }));
    m.rotation.z = Math.PI / 2;
    return pose(m, 0, 4.98, -0.75 - i * 0.95);
  });
  const lueur = pose(new THREE.PointLight(0xffffff, 0, 26, 1.6), 0, 7.2, -3.4);
  return { robot, tete, levier, fourche, lampes, lueur, roues };
}

function fabriquerSocle() {
  const g = new THREE.Group(), noir = matiere(0x2a2f36), jaune = matiere(0xffc531);
  const plaque = bloc(8.6, 0.7, 8.4, 0.3, noir); plaque.position.y = 0.05; g.add(plaque);
  const dos = bloc(8.6, 4.6, 1, 0.5, noir); dos.position.set(0, 2.2, -4.7); g.add(dos);
  const eclair = new THREE.Shape([[0.3, 1.5], [-0.8, -0.2], [-0.1, -0.2], [-0.3, -1.5], [0.8, 0.3], [0.1, 0.3]].map(([x, y]) => new THREE.Vector2(x, y)));
  const e = new THREE.Mesh(new THREE.ShapeGeometry(eclair), jaune); e.position.set(0, 2.7, -4.17); g.add(e);
  return g;
}

// --- La scène ---

export class Scene {
  static async creer(hote) {
    const visages = await (await fetch("visages.json")).json();
    return new Scene(hote, visages);
  }
  constructor(hote, visages) {
    this.hote = hote; this.visages = visages;
    this.rendu = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    this.rendu.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.rendu.shadowMap.enabled = true;
    hote.prepend(this.rendu.domElement);
    this.monde = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(32, 1, 1, 300);
    this.monde.add(new THREE.HemisphereLight(0xffffff, 0x9db8c9, 1.7));
    const soleil = this.soleil = new THREE.DirectionalLight(0xffffff, 2.2);
    soleil.castShadow = true; soleil.shadow.mapSize.set(1024, 1024);
    Object.assign(soleil.shadow.camera, { left: -16, right: 16, top: 16, bottom: -16 });
    this.monde.add(soleil, soleil.target);
    // Un tapis à carreaux : c'est lui qui montre que Cozmo avance.
    const c = Object.assign(document.createElement("canvas"), { width: 128, height: 128 }), x = c.getContext("2d");
    x.fillStyle = "#a9ddc0"; x.fillRect(0, 0, 128, 128); x.fillStyle = "#9ad3b4"; x.fillRect(0, 0, 64, 64); x.fillRect(64, 64, 64, 64);
    const tapis = new THREE.CanvasTexture(c); tapis.colorSpace = THREE.SRGBColorSpace;
    tapis.wrapS = tapis.wrapT = THREE.RepeatWrapping; tapis.repeat.set(20, 20); tapis.anisotropy = 4;
    const sol = new THREE.Mesh(new THREE.CircleGeometry(200, 48), new THREE.MeshStandardMaterial({ map: tapis, roughness: 1 }));
    sol.rotation.x = -Math.PI / 2; sol.receiveShadow = true; this.monde.add(sol);
    this.monde.fog = new THREE.Fog(0xcfeefa, 60, 150);
    this.ecran = new Ecran(visages);
    Object.assign(this, fabriquer(this.ecran));
    this.socle = fabriquerSocle();
    this.monde.add(this.robot, this.socle);
    this.bulle = hote.querySelector(".bulle");
    this.tourneVue = this.viseVue = 0.5; this.vue = new THREE.Vector3();
    this.jeton = 0;
    this.remettre(false);
    this._glisser();
    this.horloge = performance.now();
    new ResizeObserver(() => this._taille()).observe(hote);
    this._taille();
    this.rendu.setAnimationLoop(() => this._image());
  }
  get temps() { return performance.now() / 1000; }

  _taille() {
    const { clientWidth: l, clientHeight: h } = this.hote;
    if (!l || !h) return;
    this.rendu.setSize(l, h);
    this.camera.aspect = l / h; this.camera.updateProjectionMatrix();
  }
  _glisser() {
    const t = this.rendu.domElement;
    let depuis = null;
    t.style.touchAction = "pan-y";
    t.addEventListener("pointerdown", (e) => { depuis = [e.clientX, this.viseVue]; t.setPointerCapture(e.pointerId); });
    t.addEventListener("pointermove", (e) => { if (depuis) this.viseVue = depuis[1] - (e.clientX - depuis[0]) / 90; });
    for (const f of ["pointerup", "pointercancel"]) t.addEventListener(f, () => { depuis = null; });
  }

  regarderDe(cote) { this.viseVue = this.cap + (cote === "dos" ? 2.6 : 0.5); }

  remettre(auSocle) {
    this.auSocle = auSocle; this.socle.visible = auSocle;
    this.x = this.z = this.cap = 0; this.avance = [0, 0];
    this.angleTete = 5; this.hauteurBras = 3.2;
    this.saut = this.penche = 0;
    this.lumiere = { mode: "eteint", couleur: "#ffffff", t: 0 };
    this.ecran.texte = null; this.ecran.parle = false; this.ecran.visage("neutral", this.temps);
    this._dire("");
  }
  _dire(texte) { this.bulle.textContent = texte; this.bulle.hidden = !texte; }

  _image() {
    const t = this.temps;
    this.robot.position.set(this.x, this.saut + (this.auSocle ? 0.4 : 0), this.z);
    this.robot.rotation.set(0, this.cap, this.penche);
    this.tete.rotation.x = -rad(this.angleTete);
    const a = Math.asin(Math.min(1, Math.max(-1, (this.hauteurBras - 4.5) / 6.6)));
    this.levier.rotation.x = -a; this.fourche.rotation.x = a;
    for (const [roue, r, c] of this.roues) roue.rotation.x = this.avance[c < 0 ? 0 : 1] / r;
    const { mode, couleur, t: debut } = this.lumiere, p = t - debut;
    const force = mode === "eteint" ? 0 : mode === "clignote" ? (p % 0.54 < 0.27 ? 1 : 0) : mode === "respire" ? 0.5 - 0.5 * Math.cos(p * 2.9) : 1;
    for (const l of this.lampes) { l.material.emissive.set(couleur); l.material.emissiveIntensity = force * 1.6; }
    this.lueur.color.set(couleur); this.lueur.intensity = force * 260;
    this.ecran.dessiner(t);
    this.tourneVue += (this.viseVue - this.tourneVue) * 0.12;
    this.vue.lerp(new THREE.Vector3(this.x, 4.6, this.z), 0.08);
    // En hauteur, cadre plus large : il doit rester entier dans une scène étroite.
    const d = 27 * Math.max(1, 1.15 / this.camera.aspect);
    this.camera.position.set(this.vue.x + Math.sin(this.tourneVue) * d, 15 * (d / 27), this.vue.z + Math.cos(this.tourneVue) * d);
    this.camera.lookAt(this.vue);
    this.soleil.position.set(this.vue.x + 10, 26, this.vue.z + 12); this.soleil.target.position.copy(this.vue);
    this.rendu.render(this.monde, this.camera);
  }

  // --- Jouer ---

  arreter() { this.jeton++; this.ecran.parle = false; this._dire(""); }

  // Fait durer « secondes » en appelant pas(avancement de 0 à 1).
  _pendant(secondes, pas = () => {}) {
    const jeton = this.jeton, debut = this.temps;
    return new Promise((oui, non) => {
      const suite = () => {
        if (jeton !== this.jeton) return non(new Arret());
        const x = secondes > 0 ? Math.min(1, (this.temps - debut) / secondes) : 1;
        pas(x);
        if (x < 1) setTimeout(suite, 16); else oui();
      };
      suite();
    });
  }
  _vers(cle, but, secondes) {
    const de = this[cle];
    return this._pendant(secondes, (x) => { this[cle] = de + (but - de) * doux(x); });
  }
  _rouler(cm, v) {
    let fait = 0;
    return this._pendant(Math.abs(cm) / v, (x) => {
      const d = cm * x - fait; fait = cm * x;
      this.x += Math.sin(this.cap) * d; this.z += Math.cos(this.cap) * d;
      this.avance = this.avance.map((a) => a + d);
    });
  }
  _tourner(degres, v) {
    const de = this.cap, [g, d] = this.avance, arc = rad(degres) * LARGEUR_CHENILLES / 2;
    return this._pendant(Math.abs(arc) / v, (x) => { this.cap = de + rad(degres) * x; this.avance = [g - arc * x, d + arc * x]; });
  }

  // Mouvement en boucle : il finit son geste quand « encore » dit non.
  async _remuer(cle, bas, haut, encore) {
    do { await this._vers(cle, haut, 0.45); await this._vers(cle, bas, 0.45); } while (encore());
  }
  async _danser(v, encore) {
    const cap = this.cap;
    await this._tourner(22, v);
    do { await this._tourner(-44, v); await this._tourner(44, v); } while (encore());
    await this._tourner(-22, v); this.cap = cap;
  }
  // Une étape : les familles jouent en même temps, les briques d'une famille se suivent.
  async etape(briques) {
    const pistes = new Map(), debut = this.temps;
    for (const b of briques) pistes.set(b.sorte, [...(pistes.get(b.sorte) || []), b]);
    const boucle = (b) => b.position === "remue" || b.sens === "danse";
    let reste = [...pistes.values()].filter((p) => !boucle(p.at(-1))).length;
    await Promise.all([...pistes.values()].map(async (p) => {
      for (const [i, b] of p.entries()) {
        const fin = i === p.length - 1, depuis = this.temps;
        await this.brique(b, fin ? () => reste > 0 || this.temps - debut < 2 : () => this.temps - depuis < 2);
        if (!fin && (b.sorte === "visage" || b.sorte === "lumieres")) await this._pendant(0.8);
      }
      if (!boucle(p.at(-1))) reste--;
    }));
  }

  async brique(b, encore = () => false) {
    const t = this.temps;
    switch (b.sorte) {
      case "visage": this.ecran.visage(b.visage, t); return this._pendant(0.4);
      case "tete": if (b.position === "remue") return this._remuer("angleTete", 0, 35, encore);
        return this._vers("angleTete", TETES[b.position], 0.6);
      case "bras": if (b.position === "remue") return this._remuer("hauteurBras", 4, 8.5, encore);
        return this._vers("hauteurBras", BRAS[b.position], 0.6);
      case "lumieres": this.lumiere = { mode: b.mode, couleur: b.couleur, t }; return this._pendant(0.05);
      case "attendre": return this._pendant(b.secondes);
      case "parler":
        this._dire(b.texte || "…"); this.ecran.parle = true;
        try { await this._pendant(0.7 + (b.texte || "").length * 0.075); } finally { this.ecran.parle = false; this._dire(""); }
        return undefined;
      case "ecrire": {
        const defile = this.ecran.ecrire(b.texte || "…", t);
        try { await this._pendant(defile ? defile * Math.max(1, Math.round(b.secondes / defile)) : b.secondes); } finally { this.ecran.texte = null; }
        return undefined;
      }
      case "roues": {
        if (this.auSocle) return this._refuser();
        const v = VITESSES[b.vitesse];
        if (b.sens === "danse") return this._danser(v * 0.75, encore);
        if (b.sens === "avancer" || b.sens === "reculer") return this._rouler(b.sens === "avancer" ? b.valeur : -b.valeur, v);
        return this._tourner(b.sens === "gauche" ? b.valeur : -b.valeur, v * 0.75);
      }
      case "sortir_socle":
        if (!this.auSocle) return this._pendant(0.2);
        this.auSocle = false;
        return this._rouler(15, 6);
      case "retour_socle": return this._rentrer();
      case "animation": return this.auSocle ? this._refuser() : this._animer(b.animation);
      default: return undefined;
    }
  }
  async _refuser() {
    this._dire("Je suis sur mon socle !");
    try { await this._pendant(1.2); } finally { this._dire(""); }
  }
  async _rentrer() {
    if (this.auSocle) return;
    this.socle.visible = true;
    // Il vise un point devant le socle, se retourne, puis recule dessus.
    const dx = -this.x, dz = 18 - this.z, d = Math.hypot(dx, dz);
    const vers = async (cap) => { const e = Math.atan2(Math.sin(cap - this.cap), Math.cos(cap - this.cap)); await this._tourner(e * 180 / Math.PI, 6); };
    if (d > 1) { await vers(Math.atan2(dx, dz)); await this._rouler(d, 12); }
    await vers(0);
    await this._rouler(-this.z, 8);
    this.x = this.z = this.cap = 0; this.auSocle = true;
  }
  // Les vraies animations sont plus riches : ceci en donne seulement l'idée.
  async _animer(nom) {
    const e = (n) => this.ecran.visage(n, this.temps), haut = (n = 1) => this._pendant(0.35 * n, (x) => { this.saut = Math.abs(Math.sin(x * Math.PI * n)) * 1.4; });
    const danse = (n) => this._pendant(n * 0.5, (x) => { this.penche = Math.sin(x * Math.PI * 2 * n / 2) * 0.12; });
    const cap = this.cap, fois = (n) => () => --n > 0;
    try {
      if (nom === "hello") { e("happiness"); await this._vers("angleTete", 35, 0.4); await this._vers("hauteurBras", 9, 0.3); await this._vers("hauteurBras", 5, 0.25); await this._vers("hauteurBras", 9, 0.25); await this._vers("hauteurBras", 3.2, 0.4); }
      else if (nom === "happy") { e("happiness"); await Promise.all([haut(3), this._vers("angleTete", 30, 0.5)]); }
      else if (nom === "curious") { e("confusion"); await this._vers("angleTete", 25, 0.5); await this._tourner(25, 4); await this._pendant(0.4); await this._tourner(-50, 4); await this._pendant(0.4); }
      else if (nom === "celebrate") { e("excitement"); await Promise.all([this._vers("hauteurBras", 9.2, 0.4), haut(2)]); await this._tourner(360, 10); }
      else if (nom === "dance") { e("happiness"); await Promise.all([danse(8), this._pendant(4, (x) => { this.hauteurBras = 6 - 2.8 * Math.cos(x * Math.PI * 8); this.angleTete = 10 + 15 * Math.sin(x * Math.PI * 8); })]); }
      else if (nom === "pounce") { e("suspicion"); await this._rouler(-2, 4); await this._pendant(0.4); await Promise.all([this._rouler(9, 22), haut(1), this._vers("hauteurBras", 9, 0.2)]); await this._vers("hauteurBras", 3.2, 0.15); }
      else if (nom === "bored") { e("boredom"); await this._vers("angleTete", -15, 1.2); await this._pendant(1); await this._vers("angleTete", 5, 0.8); }
      else if (nom === "blink") { this.ecran.cligne = this.temps; await this._pendant(0.6); }
      else if (nom === "sleep") { e("tiredness"); await this._vers("angleTete", -20, 1.5); e("asleep"); await this._pendant(1.5); }
      else if (nom === "wake") { e("tiredness"); await this._pendant(0.6); e("surprise"); await this._vers("angleTete", 30, 0.5); await danse(2); e("neutral"); }
      else if (IMITATIONS[nom]) {
        const [visage, cri, geste] = IMITATIONS[nom];
        e(visage); this._dire(cri);
        if (geste === "saute") await haut(4);
        else if (geste === "penche") await danse(5);
        else if (geste === "hoche") await this._remuer("angleTete", -5, 30, fois(2));
        else if (geste === "bras") await this._remuer("hauteurBras", 4, 9, fois(3));
        else if (geste === "tremble") await this._pendant(1.8, (x) => { this.penche = Math.sin(x * 90) * 0.035; });
        else if (geste === "bondit") { await this._rouler(5, 14); await this._pendant(0.6); await this._rouler(-5, 8); }
        else if (geste === "non") { await this._tourner(20, 6); await this._tourner(-40, 6); await this._tourner(40, 6); await this._tourner(-20, 6); }
        else if (geste === "tourne") await this._tourner(360, 8);
        else await this._vers("angleTete", -15, 1.2);
        await this._pendant(0.6); await this._vers("angleTete", 5, 0.3);
      }
    } finally { this.saut = this.penche = 0; this._dire(""); this.cap = cap; }
  }

  // Joue tout un numéro. « montrer » reçoit les positions des briques en cours.
  async jouer({ briques, fois = 1 }, montrer = () => {}) {
    this.arreter();
    const jeton = this.jeton, premier = briques.find((b) => b.sorte.endsWith("_socle"));
    this.remettre(premier?.sorte === "sortir_socle");
    this.regarderDe("face");
    try {
      await this._pendant(0.3);
      for (let n = 0; n < fois; n++) {
        for (let i = 0; i < briques.length;) {
          let j = i;
          while (briques[j].ensemble && j < briques.length - 1) j++;
          const ici = briques.slice(i, j + 1);
          montrer(ici.map((_, k) => i + k));
          await this.etape(ici);
          i = j + 1;
        }
      }
      return true;
    } catch (e) {
      if (!(e instanceof Arret)) throw e;
      return false;
    } finally { if (jeton === this.jeton) montrer([]); }
  }
}

// Petite image d'un visage, pour les boutons.
export function vignette(visages, nom) {
  const im = Ecran.decoder(visages[nom]), t = Object.assign(document.createElement("canvas"), { width: 128, height: 64 }), x = t.getContext("2d");
  x.fillStyle = "#050a10"; x.fillRect(0, 0, 128, 64); x.drawImage(im, 0, 0);
  t.setAttribute("aria-hidden", "true");
  return t;
}
