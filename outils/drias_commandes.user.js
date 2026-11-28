// ==UserScript==
// @name         FLORA · Commandes DRIAS-2020 France (une à la fois)
// @namespace    flora2050
// @version      1.3
// @description  Commande les simulations DRIAS-2020 quotidiennes corrigées (NetCDF) sur toute la France, une à la fois : formulaire → valider → re-valider → panier → attente dans la boîte de réception → téléchargement → commande suivante.
// @match        https://www.drias-climat.fr/drias_prod/*
// @match        https://drias-climat.fr/drias_prod/*
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        unsafeWindow
// @run-at       document-end
// ==/UserScript==

/*
 * Parcours (une seule requête de données quotidiennes par commande, exigence du portail) :
 *   FORMULAIRE  achat/parametrage/index.jsp?idProduit=3EUROCRDX2019-TQ2
 *               ligne du tableau (jeu de données) → dates → rectangle France N 51.2 S 41.2 O -5.3 E 9.7 → 4 paramètres → Valider
 *   CONFIRMER   page de contrôle (_checkParams.jsp) → bouton Valider (2e validation)
 *   PANIER      achat/visualisationPanier/visualisationPanierDriasEnCours.jsp → Valider le panier
 *   ATTENTE     suiviCommandesDrias/Drias_menuReceptionCommandes.jsp, actualisée toutes les 60 s,
 *               jusqu'à ce que la requête soit prête
 *   TELECHARGER clic sur le lien de la requête ; la commande suivante ne part qu'ensuite.
 * L'état est gardé par Tampermonkey : on peut fermer l'onglet et reprendre.
 * Les fenêtres alert/confirm du portail sont interceptées (une alerte = arrêt, avec son texte dans le journal).
 */
(function () {
  "use strict";

  // ------------------------------------------------------------------ réglages
  const PRODUIT = "3EUROCRDX2019-TQ2";
  const BASE = "/drias_prod";
  const URL_FORMULAIRE = `${BASE}/achat/parametrage/index.jsp?idProduit=${PRODUIT}`;
  const URL_PANIER = `${BASE}/achat/visualisationPanier/visualisationPanierDriasEnCours.jsp`;
  const URL_RECEPTION = `${BASE}/suiviCommandesDrias/Drias_menuReceptionCommandes.jsp`;
  const URL_JEUX = "/serveur/ressources/drias/scenarios/arrays_DRIAS2020.txt";
  const PARAMETRES = ["tasminAdjust", "tasmaxAdjust", "tasAdjust", "prtotAdjust"];
  const DEBUT_HISTORIQUE = 1990;        // comme NEX : 1990-2005 pour la partie historique
  const POINTS_MIN = 8000;              // grille SAFRAN France : ~8 981 points (max du portail : 9 000)
  // Rectangle « toute la France » (la grille SAFRAN ne couvre que la France : aucun point étranger)
  const RECTANGLE = { nord: 51.2, sud: 41.2, ouest: -5.3, est: 9.7 };
  const ACTUALISATION_S = 60;           // boîte de réception
  const ATTENTE_APRES_TELECHARGEMENT_S = 20;

  const W = unsafeWindow;
  const ici = location.pathname;
  const estPage = (motif) => ici.indexOf(motif) >= 0;
  // Le portail est en frames : le script tourne dans chacune, on n'agit que dans le contenu.
  if (estPage("bandeau") || estPage("arbre") || document.querySelector("frameset")) return;

  // ------------------------------------------------------------------ état persistant
  const lire = (k, d) => GM_getValue("drias." + k, d);
  const ecrire = (k, v) => GM_setValue("drias." + k, v);
  const etat = () => lire("etat", "ARRET");
  const jobs = () => lire("jobs", []);
  const idx = () => lire("idx", 0);
  const job = () => jobs()[idx()];

  function journal(msg) {
    const l = lire("journal", []);
    l.push(`${new Date().toLocaleTimeString()} ${msg}`);
    ecrire("journal", l.slice(-60));
    console.log("[DRIAS]", msg);
    dessiner();
  }

  function changer(e, msg) {
    ecrire("etat", e);
    ecrire("depuis", Date.now());
    if (msg) journal(msg);
    dessiner();
  }

  function arreter(msg) {
    changer("ARRET", "⛔ " + msg);
  }

  // Alertes et confirmations du portail : jamais bloquantes ; une alerte pendant le parcours = arrêt.
  W.alert = function (m) {
    journal("Alerte du portail : " + String(m).trim().replace(/\s+/g, " "));
    if (etat() !== "ARRET") arreter("arrêt sur alerte (voir ci-dessus)");
  };
  W.confirm = function (m) {
    journal("Confirmation acceptée : " + String(m).trim().replace(/\s+/g, " ").slice(0, 120));
    return true;
  };

  // ------------------------------------------------------------------ outils
  const attendre = (ms) => new Promise((r) => setTimeout(r, ms));
  async function attendreQue(test, delaiMs, quoi) {
    const t0 = Date.now();
    while (Date.now() - t0 < delaiMs) {
      try { const v = test(); if (v) return v; } catch (e) { /* page pas prête */ }
      await attendre(500);
    }
    throw new Error("délai dépassé : " + quoi);
  }
  const texte = (el) => (el.value || el.innerText || el.textContent || el.title || el.alt || "").trim();

  // Bouton ou lien dont le libellé correspond, en écartant Annuler / Retour / Supprimer.
  function bouton(motif) {
    const els = [...document.querySelectorAll('input[type=button],input[type=submit],input[type=image],button,a,img[onclick]')];
    return els.find((el) => motif.test(texte(el)) && !/annuler|retour|supprimer|effacer|vider/i.test(texte(el)));
  }

  // Mode pas à pas : chaque action attend un clic sur « Étape suivante ».
  async function autorise(action) {
    if (!lire("pasApas", true)) return true;
    ecrire("enAttente", action);
    dessiner();
    await attendreQue(() => lire("go", false), 24 * 3600e3, "validation manuelle");
    ecrire("go", false);
    ecrire("enAttente", "");
    dessiner();
    return etat() !== "ARRET";
  }

  // ------------------------------------------------------------------ liste des jeux de données
  async function chargerJobs(avecRcp26) {
    const r = await fetch(URL_JEUX, { credentials: "include" });
    const brut = await r.text();
    const lignes = JSON.parse(brut).aaData;
    const nettoie = (s) => String(s).replace(/<[^>]*>/g, "").replace(/&nbsp;/g, " ").trim();
    return lignes.map((l, i) => {
      const [, ident, scen, periode] = l.map(nettoie);
      const hist = /^hist|^r[ée]f/i.test(scen);
      const [a1, a2] = periode.split("-").map((x) => parseInt(x, 10));
      return {
        rang: i, ident, scen, periode,
        debut: hist ? Math.max(a1, DEBUT_HISTORIQUE) : a1, fin: a2,
        statut: !avecRcp26 && /2\.6/.test(scen) ? "ignoré (RCP2.6)" : "à faire",
      };
    });
  }

  async function refsExistantes() {
    const html = await (await fetch(URL_RECEPTION, { credentials: "include" })).text();
    return [...new Set((html.match(/\b20\d{11}\b/g) || []))];
  }

  function prochain() {
    const l = jobs();
    let i = idx();
    while (i < l.length && l[i].statut !== "à faire") i++;
    ecrire("idx", i);
    return i < l.length;
  }

  function marquer(statut) {
    const l = jobs();
    if (l[idx()]) { l[idx()].statut = statut; ecrire("jobs", l); }
  }

  // ------------------------------------------------------------------ étapes
  async function etapeFormulaire() {
    const j = job();
    journal(`Formulaire : ${j.ident} · ${j.scen} (${j.debut}-${j.fin}), ligne ${j.rang + 1}`);
    const nodes = await attendreQue(() => W.oTable && W.oTable.fnGetNodes().length > j.rang && W.oTable.fnGetNodes(),
      60e3, "tableau des jeux de données");

    // 1. Jeu de données : une seule ligne sélectionnée
    for (const n of nodes) n.classList.remove("selected");
    nodes[j.rang].classList.add("selected");
    W.updateRefTempo();
    const net = (x) => String(x).replace(/<[^>]*>/g, "").replace(/&nbsp;/g, " ").trim();
    const choisi = `${net(W.fnGetSelected_Modele(W.oTable))} ${net(W.fnGetSelectedItem(W.oTable, 2))}`;
    if (choisi !== `${j.ident} ${j.scen}`) return arreter(`ligne sélectionnée inattendue : ${choisi} (attendu ${j.ident} ${j.scen})`);

    // 2. Période
    document.formulaire.dateDeb.value = j.debut;
    document.formulaire.dateFin.value = j.fin;

    // 3. Points de grille : rectangle de toute la France, sinon le bouton « France » du portail
    const n = await selectionnerFrance();
    const nmax = parseInt(document.formulaire.nbrePointsMax.value, 10);
    if (n > nmax) return arreter(`${n} points pour un maximum de ${nmax}`);

    // 4. Paramètres : exactement les 4 attendus
    for (const cb of document.querySelectorAll('input[name="listeParam"]')) cb.checked = PARAMETRES.includes(cb.value);
    W.compteSelectedParams();
    const nb = parseInt(document.formulaire.nbParam.value, 10);
    if (nb !== PARAMETRES.length) return arreter(`${nb} paramètres cochés au lieu de ${PARAMETRES.length}`);

    journal(`Rempli : ${choisi}, ${j.debut}-${j.fin}, ${n} points, ${PARAMETRES.join(" ")}`);
    if (!(await autorise("Valider le formulaire"))) return;
    changer("CONFIRMER", "Formulaire validé (1re validation)");
    W.controleAndCreateXML();           // une erreur de contrôle passe par alert → arrêt
  }

  const nbPoints = () => parseInt(document.getElementById("nbrePoints").value, 10) || 0;

  // Écrit une valeur dans une case du rectangle comme au clavier, puis quitte la case :
  // c'est la sortie de la case (focusout) qui fait bouger le bord du rectangle sur la carte.
  async function saisir(id, v) {
    const el = document.getElementById(id);
    el.focus();
    el.value = String(v);
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    if (W.jQuery) W.jQuery(el).trigger("focusout"); else el.dispatchEvent(new FocusEvent("focusout", { bubbles: true }));
    el.blur();
    await attendre(700);
  }

  // Sans la carte : même appel serveur que le bouton « France » du portail, filtré sur le rectangle,
  // puis même fonction de remplissage (callBackselectedPoints) que le portail.
  async function pointsSansCarte() {
    const R = RECTANGLE;
    const grille = W.grille || "grille_sim2.txt";
    const r = await fetch(`${BASE}/_composantsHTML/utils/refGeo_html5/serveurs/getPoints.jsp`, {
      method: "POST", credentials: "include",
      headers: { "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8" },
      body: `GRILLE=${encodeURIComponent(grille)}&TYPE=france`,
    });
    const brut = await r.text();
    let pts = brut.split("_").map((t) => t.split(";")).filter((c) => c.length >= 3 && !isNaN(parseInt(c[0], 10)))
      .map((c) => ({ num: parseInt(c[0], 10), x: parseFloat(c[1]), y: parseFloat(c[2]) }));
    if (!pts.length) throw new Error(`réponse inattendue du serveur (${brut.slice(0, 80)})`);
    const enDegres = pts.every((p) => Math.abs(p.x) <= 180 && Math.abs(p.y) <= 90);
    if (enDegres) {
      // x = longitude, y = latitude ; sinon l'inverse
      const dans = (lon, lat) => lat <= R.nord && lat >= R.sud && lon >= R.ouest && lon <= R.est;
      const a = pts.filter((p) => dans(p.x, p.y)), b = pts.filter((p) => dans(p.y, p.x));
      pts = a.length >= b.length ? a : b;
    }
    pts.sort((p, q) => p.num - q.num);
    const plages = [];
    for (let i = 0; i < pts.length; ) {
      let j = i;
      while (j + 1 < pts.length && pts[j + 1].num === pts[j].num + 1) j++;
      plages.push(i === j ? `${pts[i].num}` : `${pts[i].num}-${pts[j].num}`);
      i = j + 1;
    }
    W.callBackselectedPoints(pts.length, plages.join(";"));
    journal(`Points sans carte (${enDegres ? "rectangle N " + R.nord + " S " + R.sud + " O " + R.ouest + " E " + R.est : "grille France entière"}) : ${pts.length} points, ${plages.length} plages`);
    return nbPoints();
  }

  async function selectionnerFrance() {
    try {
      const n = await pointsSansCarte();
      if (n >= POINTS_MIN) return n;
      journal(`Seulement ${n} points sans la carte : essai par les cases du rectangle`);
    } catch (e) {
      journal(`Points sans carte impossibles (${e.message}) : essai par les cases du rectangle`);
    }
    return selectionnerParCases();
  }

  async function selectionnerParCases() {
    const R = RECTANGLE;
    const lu = (id) => parseFloat(String(document.getElementById(id).value).replace(",", "."));
    try {
      // Outil « zone rectangulaire » : le rectangle par défaut (centre de la carte) apparaît avec ses 4 cases
      document.getElementById("menuZoneRectangulaire").click();
      await attendreQue(() => !isNaN(lu("north")) && !isNaN(lu("south")), 15e3, "cases du rectangle");
      // Ordre : nord puis sud, ouest puis est (le portail refuse nord <= sud ou ouest >= est)
      await saisir("north", R.nord);
      await saisir("south", R.sud);
      await saisir("west", R.ouest);
      await saisir("east", R.est);
      const lus = { nord: lu("north"), sud: lu("south"), ouest: lu("west"), est: lu("east") };
      journal(`Cases du rectangle : N ${lus.nord} S ${lus.sud} O ${lus.ouest} E ${lus.est}`);
      // Le portail cale les bords sur la grille : on tolère 0,3° d'écart
      if (Object.keys(R).some((k) => !(Math.abs(lus[k] - R[k]) <= 0.3)))
        throw new Error("les cases n'ont pas gardé les valeurs saisies");
      W.selectedBoxCarre.fireSelectedFeatures();          // comme le relâchement de la souris après un tracé
      const n = await attendreQue(() => nbPoints() >= POINTS_MIN && nbPoints(), 60e3, "points du rectangle");
      journal(`Rectangle N ${R.nord} S ${R.sud} O ${R.ouest} E ${R.est} : ${n} points`);
      return n;
    } catch (e) {
      journal(`Rectangle non appliqué (${e.message}, ${nbPoints()} points) : bouton « France » du portail, même grille SAFRAN complète`);
      document.getElementById("select_france").click();
      const n = await attendreQue(() => nbPoints() >= POINTS_MIN && nbPoints(), 120e3, "points France");
      journal(`Bouton France : ${n} points`);
      return n;
    }
  }

  async function etapeConfirmer() {
    // Arrivé directement au panier : pas de page de contrôle, la requête y est déjà
    if (estPage("visualisationPanier")) { changer("PANIER", "Requête ajoutée au panier"); return etapePanier(); }
    // Page de contrôle après le formulaire : 2e validation (ajout au panier)
    const b = await attendreQue(() => bouton(/valider|confirmer|ajouter|continuer/i), 20e3, "bouton de 2e validation")
      .catch(() => null);
    if (!b) {
      journal(`Pas de bouton de validation sur ${ici} : on passe au panier`);
      changer("PANIER");
      return location.assign(URL_PANIER);
    }
    if (!(await autorise(`2e validation : « ${texte(b)} »`))) return;
    changer("PANIER", `2e validation : « ${texte(b)} »`);
    b.click();
  }

  async function etapePanier() {
    if (!estPage("visualisationPanier")) return location.assign(URL_PANIER);
    const contenu = document.body.innerText;
    if (/panier est vide|aucun (élément|produit)/i.test(contenu)) return arreter("panier vide : la requête n'a pas été ajoutée");
    const b = await attendreQue(() => bouton(/valider|commander/i), 20e3, "bouton de validation du panier").catch(() => null);
    if (!b) return arreter("bouton de validation du panier introuvable (faire la validation à la main puis « Reprendre »)");
    if (!(await autorise(`Valider le panier : « ${texte(b)} »`))) return;
    changer("ATTENTE", `Panier validé : « ${texte(b)} »`);
    b.click();
  }

  // Lignes de la boîte de réception : référence, statut, cellule « Télécharger »
  function lignesReception() {
    return [...document.querySelectorAll("tr")].map((tr) => {
      const tds = [...tr.children].filter((c) => c.tagName === "TD");
      if (tds.length < 5) return null;
      const ref = (tds[0].innerText.match(/\b20\d{11}\b/) || [])[0];
      if (!ref) return null;
      const cell = tds[tds.length - 1];
      const lien = cell.querySelector("a[href]:not([href='#']), a[onclick], input[type=button], input[type=image], img[onclick], button");
      return { ref, statut: tds[1].innerText.trim(), lien };
    }).filter(Boolean);
  }

  async function etapeAttente() {
    if (!estPage("Drias_menuReceptionCommandes")) return location.assign(URL_RECEPTION);
    await attendre(1500);
    const ignorees = new Set(lire("refsIgnorees", []));
    const lignes = lignesReception();
    let cible = lire("refCible", "");
    if (!cible) {
      const nouvelles = lignes.filter((l) => !ignorees.has(l.ref)).map((l) => l.ref).sort();
      cible = nouvelles.pop() || "";
      if (cible) { ecrire("refCible", cible); journal(`Requête ${cible} : ${job().ident} ${job().scen}`); }
    }
    const ligne = lignes.find((l) => l.ref === cible);
    if (ligne && /[ée]chec|erreur|annul|rejet/i.test(ligne.statut)) {
      journal(`Requête ${cible} en échec (« ${ligne.statut} ») : on passe à la suivante`);
      marquer("échec " + cible);
      return suivante(cible);
    }
    if (ligne && ligne.lien) {
      if (!(await autorise(`Télécharger la requête ${cible}`))) return;
      ecrire("clics", []);
      changer("TELECHARGER", `Téléchargement de ${cible} lancé`);
      ligne.lien.click();
      await attendre(ATTENTE_APRES_TELECHARGEMENT_S * 1000);
      if (etat() === "TELECHARGER" && estPage("Drias_menuReceptionCommandes")) termine(cible);
      return;
    }
    const minutes = Math.round((Date.now() - lire("depuis", Date.now())) / 60000);
    ecrire("info", cible ? `Requête ${cible} : « ${ligne ? ligne.statut : "?"} » depuis ${minutes} min`
      : `En attente de l'arrivée de la requête dans la boîte de réception (${minutes} min)`);
    dessiner();
    setTimeout(() => { if (etat() === "ATTENTE") location.reload(); }, ACTUALISATION_S * 1000);
  }

  // Si le lien ouvre une page de fichiers : clic sur chaque fichier, une fois
  async function etapeTelecharger() {
    const cible = lire("refCible", "");
    if (estPage("Drias_menuReceptionCommandes")) return termine(cible);
    const clics = new Set(lire("clics", []));
    const fichiers = [...document.querySelectorAll("a[href]")].filter((a) =>
      /\.(zip|nc|tar|gz|tgz)(\?|$)/i.test(a.href) || /t[ée]l[ée]charger/i.test(texte(a)));
    for (const a of fichiers) {
      if (clics.has(a.href)) continue;
      clics.add(a.href); ecrire("clics", [...clics]);
      journal("Fichier : " + (a.href.split("/").pop() || texte(a)));
      a.click();
      await attendre(3000);
    }
    await attendre(ATTENTE_APRES_TELECHARGEMENT_S * 1000);
    termine(cible);
  }

  function termine(cible) {
    marquer("téléchargé " + cible);
    suivante(cible);
  }

  function suivante(cible) {
    const ign = lire("refsIgnorees", []);
    if (cible) { ign.push(cible); ecrire("refsIgnorees", ign); }
    ecrire("refCible", "");
    ecrire("idx", idx() + 1);
    if (!prochain()) return changer("ARRET", "✅ Toutes les commandes sont téléchargées");
    changer("FORMULAIRE", `Commande suivante : ${job().ident} ${job().scen}`);
    location.assign(URL_FORMULAIRE);
  }

  // ------------------------------------------------------------------ démarrage
  async function demarrer() {
    const avec26 = document.getElementById("drias-rcp26").checked;
    try {
      const l = await chargerJobs(avec26);
      const refs = await refsExistantes();
      ecrire("jobs", l); ecrire("idx", 0); ecrire("refCible", ""); ecrire("refsIgnorees", refs);
      ecrire("pasApas", document.getElementById("drias-pas").checked);
      journal(`${l.length} jeux de données, ${l.filter((j) => j.statut === "à faire").length} à commander ; ${refs.length} requêtes déjà présentes ignorées`);
      if (!prochain()) return arreter("rien à commander");
      changer("FORMULAIRE");
      location.assign(URL_FORMULAIRE);
    } catch (e) {
      arreter("démarrage impossible : " + e.message);
    }
  }

  function reprendre() {
    if (!jobs().length) return demarrer();
    ecrire("pasApas", document.getElementById("drias-pas").checked);
    const e = lire("reprise", "FORMULAIRE");
    if (!prochain()) return arreter("rien à reprendre");
    changer(e, `Reprise (${e}) : ${job().ident} ${job().scen}`);
    location.reload();
  }

  async function executer() {
    const e = etat();
    try {
      if (e === "FORMULAIRE") {
        if (!estPage("achat/parametrage/index.jsp")) return location.assign(URL_FORMULAIRE);
        ecrire("reprise", "FORMULAIRE");
        await etapeFormulaire();
      } else if (e === "CONFIRMER") {
        if (estPage("achat/parametrage/index.jsp")) return;      // soumission en cours
        await etapeConfirmer();
      } else if (e === "PANIER") {
        ecrire("reprise", "PANIER");
        await etapePanier();
      } else if (e === "ATTENTE") {
        ecrire("reprise", "ATTENTE");
        await etapeAttente();
      } else if (e === "TELECHARGER") {
        await etapeTelecharger();
      }
    } catch (err) {
      arreter(`${e} : ${err.message}`);
    }
  }

  // ------------------------------------------------------------------ panneau
  let panneau;
  function dessiner() {
    if (!document.body) return;
    if (!panneau) {
      panneau = document.createElement("div");
      panneau.style.cssText = "position:fixed;right:8px;bottom:8px;z-index:99999;width:430px;max-height:70vh;overflow:auto;"
        + "background:#fff;border:2px solid #2a6;border-radius:6px;padding:8px;font:12px/1.35 Arial,sans-serif;color:#222;box-shadow:0 2px 10px #0004";
      document.body.appendChild(panneau);
      panneau.addEventListener("click", (ev) => {
        const id = ev.target.id;
        if (id === "drias-start") demarrer();
        else if (id === "drias-reprendre") reprendre();
        else if (id === "drias-stop") arreter("arrêt manuel");
        else if (id === "drias-go") ecrire("go", true);
        else if (id === "drias-reset") {
          ecrire("jobs", []); ecrire("idx", 0); ecrire("refCible", ""); ecrire("refsIgnorees", []); ecrire("journal", []);
          arreter("réinitialisé");
        }
        else if (id === "drias-skip") { marquer("passé à la main"); suivante(lire("refCible", "")); }
      });
    }
    const l = jobs(), i = idx(), j = l[i];
    const faits = l.filter((x) => /^téléchargé/.test(x.statut)).length;
    const aFaire = l.filter((x) => x.statut === "à faire").length;
    const attente = lire("enAttente", "");
    panneau.innerHTML = `
      <b>FLORA · commandes DRIAS France</b> — état : <b>${etat()}</b><br>
      ${l.length ? `${faits} téléchargées, ${aFaire} restantes sur ${l.length}` : "Pas encore démarré"}<br>
      ${j && etat() !== "ARRET" ? `En cours : <b>${j.ident} · ${j.scen}</b> (${j.debut}-${j.fin})<br>` : ""}
      ${lire("info", "") && etat() === "ATTENTE" ? `<i>${lire("info", "")}</i><br>` : ""}
      ${attente ? `<div style="background:#ffd;padding:4px;margin:4px 0">Prochaine action : <b>${attente}</b>
         <button id="drias-go">Étape suivante ▶</button></div>` : ""}
      <label><input type="checkbox" id="drias-pas" ${lire("pasApas", true) ? "checked" : ""}> pas à pas</label>
      <label><input type="checkbox" id="drias-rcp26" checked> inclure RCP2.6</label><br>
      <button id="drias-start">Démarrer (tout recharger)</button>
      <button id="drias-reprendre">Reprendre</button>
      <button id="drias-stop">Arrêter</button>
      <button id="drias-skip" title="Marquer la commande en cours comme faite et passer à la suivante">Passer</button>
      <button id="drias-reset">Réinitialiser</button>
      <details ${l.length ? "" : "open"}><summary>Commandes</summary>
        ${l.map((x, k) => `<div style="${k === i ? "font-weight:bold" : ""}">${k + 1}. ${x.ident} · ${x.scen} — ${x.statut}</div>`).join("")}
      </details>
      <details open><summary>Journal</summary><div style="font-family:monospace;font-size:11px">
        ${lire("journal", []).slice(-15).reverse().map((m) => m.replace(/</g, "&lt;")).join("<br>")}</div></details>`;
    const pas = document.getElementById("drias-pas");
    pas.onchange = () => ecrire("pasApas", pas.checked);
  }

  dessiner();
  executer();
})();
