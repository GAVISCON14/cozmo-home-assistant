// Ce que Cozmo sait montrer et jouer : commun à la première page et à l'Atelier.
export const VISAGES = { neutral: "Normal", happiness: "Content", excitement: "Excité", amazement: "Émerveillé", surprise: "Surpris",
  pleading: "Suppliant", vulnerability: "Fragile", confusion: "Perdu", skepticism: "Sceptique", suspicion: "Méfiant",
  annoyance: "Agacé", anger: "Fâché", fury: "Furieux", disgust: "Dégoûté", rejection: "Vexé", sadness: "Triste",
  disappointment: "Déçu", despair: "Désespéré", guilt: "Coupable", embarrassment: "Gêné", fear: "Peur", horror: "Horrifié",
  boredom: "Ennui", tiredness: "Fatigué", asleep: "Endormi" };
export const SPECTACLES = {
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
export const ANIMATIONS = Object.assign({}, ...Object.values(SPECTACLES));

// Image de 128 x 64 à partir des points du robot.
export function decoder(base) {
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

// Petite image d'un visage, pour les boutons.
export function vignette(visages, nom) {
  const im = decoder(visages[nom]), t = Object.assign(document.createElement("canvas"), { width: 128, height: 64 }), x = t.getContext("2d");
  x.fillStyle = "#050a10"; x.fillRect(0, 0, 128, 64); x.drawImage(im, 0, 0);
  t.setAttribute("aria-hidden", "true");
  return t;
}
