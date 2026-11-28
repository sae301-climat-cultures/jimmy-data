// ==UserScript==
// @name         FLORA · Remplissage du formulaire DRIAS-2020 (France)
// @namespace    flora2050
// @version      2.0
// @description  Remplit seulement la page de commande DRIAS-2020 : période, points de toute la France, 4 paramètres. Le jeu de données, la validation, le panier et le téléchargement restent manuels.
// @match        https://www.drias-climat.fr/drias_prod/achat/parametrage/*
// @match        https://drias-climat.fr/drias_prod/achat/parametrage/*
// @grant        unsafeWindow
// @run-at       document-end
// ==/UserScript==

/*
 * Utilisation : choisir soi-même une ligne du tableau (jeu de données), puis cliquer « Remplir » dans le
 * panneau vert. Le script règle :
 *   - la période : 1990-2005 pour une ligne Historique, toute la période (2006-2100) pour une ligne RCP ;
 *   - les points : toute la France, rectangle N 51.2 S 41.2 O -5.3 E 9.7 (environ 9 000 points) ;
 *   - les paramètres : tasminAdjust, tasmaxAdjust, tasAdjust, prtotAdjust, et rien d'autre.
 * Il ne clique jamais sur Valider : vérifier, puis valider et passer le panier à la main.
 */
(function () {
  "use strict";

  const W = unsafeWindow;
  if (!document.formulaire || !document.getElementById("nbrePoints")) return;   // pas la page de commande

  const BASE = "/drias_prod";
  const PARAMETRES = ["tasminAdjust", "tasmaxAdjust", "tasAdjust", "prtotAdjust"];
  const DEBUT_HISTORIQUE = 1990;
  const RECTANGLE = { nord: 51.2, sud: 41.2, ouest: -5.3, est: 9.7 };
  const POINTS_MIN = 8000;

  const attendre = (ms) => new Promise((r) => setTimeout(r, ms));
  const net = (x) => String(x || "").replace(/<[^>]*>/g, "").replace(/&nbsp;/g, " ").trim();
  const nbPoints = () => parseInt(document.getElementById("nbrePoints").value, 10) || 0;
  const lignes = [];
  function journal(m, ok) {
    lignes.push(`${ok === false ? "⚠ " : ok ? "✔ " : ""}${m}`);
    dessiner();
  }

  // ------------------------------------------------------------------ 1. période
  function periode() {
    const modele = net(W.fnGetSelected_Modele(W.oTable));
    const scen = net(W.fnGetSelectedItem(W.oTable, 2));
    const per = net(W.fnGetSelected_Periode(W.oTable));
    if (!modele) throw new Error("aucune ligne sélectionnée dans le tableau");
    let [a1, a2] = per.split("-").map((x) => parseInt(x, 10));
    if (/^hist|^r[ée]f/i.test(scen)) a1 = Math.max(a1, DEBUT_HISTORIQUE);
    document.formulaire.dateDeb.value = a1;
    document.formulaire.dateFin.value = a2;
    journal(`Jeu de données : ${modele} · ${scen} → période ${a1}-${a2}`, true);
  }

  // ------------------------------------------------------------------ 2. points
  // Même appel serveur que le choix « France » du portail, filtré sur le rectangle, puis même
  // fonction de remplissage que le portail : la carte n'est pas utilisée.
  async function points() {
    const R = RECTANGLE;
    const r = await fetch(`${BASE}/_composantsHTML/utils/refGeo_html5/serveurs/getPoints.jsp`, {
      method: "POST", credentials: "include",
      headers: { "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8" },
      body: `GRILLE=${encodeURIComponent(W.grille || "grille_sim2.txt")}&TYPE=france`,
    });
    const brut = await r.text();
    let pts = brut.split("_").map((t) => t.split(";")).filter((c) => c.length >= 3 && !isNaN(parseInt(c[0], 10)))
      .map((c) => ({ num: parseInt(c[0], 10), x: parseFloat(c[1]), y: parseFloat(c[2]) }));
    if (!pts.length) throw new Error(`réponse inattendue du serveur : ${brut.slice(0, 80)}`);
    if (pts.every((p) => Math.abs(p.x) <= 180 && Math.abs(p.y) <= 90)) {
      const dans = (lon, lat) => lat <= R.nord && lat >= R.sud && lon >= R.ouest && lon <= R.est;
      const a = pts.filter((p) => dans(p.x, p.y)), b = pts.filter((p) => dans(p.y, p.x));
      pts = a.length >= b.length ? a : b;
    }
    pts.sort((p, q) => p.num - q.num);
    const plages = [];
    for (let i = 0; i < pts.length;) {
      let j = i;
      while (j + 1 < pts.length && pts[j + 1].num === pts[j].num + 1) j++;
      plages.push(i === j ? `${pts[i].num}` : `${pts[i].num}-${pts[j].num}`);
      i = j + 1;
    }
    W.callBackselectedPoints(pts.length, plages.join(";"));
    const n = nbPoints(), nmax = parseInt(document.formulaire.nbrePointsMax.value, 10);
    if (n < POINTS_MIN || n > nmax) throw new Error(`${n} points (attendu entre ${POINTS_MIN} et ${nmax})`);
    journal(`Points : ${n} (rectangle N ${R.nord} S ${R.sud} O ${R.ouest} E ${R.est})`, true);
  }

  // Secours : le bouton « France » du portail (même grille SAFRAN complète)
  async function pointsParBoutonFrance() {
    document.getElementById("select_france").click();
    for (let t = 0; t < 240 && nbPoints() < POINTS_MIN; t++) await attendre(500);
    if (nbPoints() < POINTS_MIN) throw new Error(`${nbPoints()} points après le bouton France`);
    journal(`Points : ${nbPoints()} (bouton France du portail)`, true);
  }

  // ------------------------------------------------------------------ 3. paramètres
  function parametres() {
    for (const cb of document.querySelectorAll('input[name="listeParam"]')) cb.checked = PARAMETRES.includes(cb.value);
    W.compteSelectedParams();
    const coches = [...document.querySelectorAll('input[name="listeParam"]:checked')].map((c) => c.value);
    if (coches.length !== PARAMETRES.length) throw new Error(`paramètres cochés : ${coches.join(", ")}`);
    journal(`Paramètres : ${coches.join(", ")}`, true);
  }

  async function remplir() {
    lignes.length = 0;
    try { periode(); } catch (e) { return journal("Période : " + e.message, false); }
    try { await points(); } catch (e) {
      journal(`Points sans carte impossibles (${e.message}) : bouton France`, false);
      try { await pointsParBoutonFrance(); } catch (e2) { return journal("Points : " + e2.message, false); }
    }
    try { parametres(); } catch (e) { return journal(e.message, false); }
    journal("Prêt : vérifier puis cliquer sur « Valider » en bas de la page.", true);
  }

  // ------------------------------------------------------------------ panneau
  let panneau;
  function dessiner() {
    if (!panneau) {
      panneau = document.createElement("div");
      panneau.style.cssText = "position:fixed;right:8px;bottom:8px;z-index:99999;width:380px;background:#fff;"
        + "border:2px solid #2a6;border-radius:6px;padding:8px;font:12px/1.4 Arial,sans-serif;color:#222;box-shadow:0 2px 10px #0004";
      document.body.appendChild(panneau);
      panneau.addEventListener("click", (e) => { if (e.target.id === "drias-remplir") remplir(); });
    }
    panneau.innerHTML = `<b>FLORA · formulaire DRIAS (France)</b><br>
      1. Choisir la ligne du tableau &nbsp; 2. <button id="drias-remplir">Remplir</button> &nbsp; 3. Valider à la main
      <div style="margin-top:6px">${lignes.map((l) => l.replace(/</g, "&lt;")).join("<br>")}</div>`;
  }

  dessiner();
})();
