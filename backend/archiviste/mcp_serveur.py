"""Serveur MCP local de l'Archiviste (stdio).

Permet à la Console personnelle (artifact Claude) d'afficher les chiffres de
l'index et de chercher un document, quand elle est ouverte dans l'app Claude
du poste où l'Archiviste est installé. L'app Claude lance ce serveur elle-même
(« python -m archiviste mcp ») et lui parle par l'entrée/sortie standard.

Outils :
- etat          : documents indexés, taille, doublons, dernier inventaire (lecture seule)
- propositions  : nombre de propositions de classement, renommage, corbeille (lecture seule)
- rechercher    : recherche par mots-clés et filtres (lecture seule)
- ouvrir        : ouvre un document (ou son dossier) sur ce poste ; ne modifie rien

Aucun outil ne déplace, ne renomme ni ne supprime de fichier.
Protocole : JSON-RPC 2.0, un message par ligne (transport stdio de MCP).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from .config import Config
from .db import connecter

RACINE_PROJET = Path(__file__).resolve().parent.parent.parent
VERSION_PROTOCOLE = "2025-06-18"
# Un inventaire sans fin enregistrée depuis plus longtemps est considéré comme interrompu.
SCAN_MAX_S = 6 * 3600


def charger_env(fichier: Path | None = None) -> None:
    """Charge le .env du projet (comme scripts/env.ps1) sans écraser l'environnement existant."""
    fichier = fichier or (RACINE_PROJET / ".env")
    if not fichier.is_file():
        return
    for ligne in fichier.read_text(encoding="utf-8-sig").splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#") or "=" not in ligne:
            continue
        nom, valeur = ligne.split("=", 1)
        os.environ.setdefault(nom.strip(), valeur.strip())


# ------------------------------------------------------------------ outils

def outil_etat(conn, config: Config, _args: dict) -> dict:
    from .doublons import groupes_doublons

    n, taille = conn.execute("SELECT COUNT(*), COALESCE(SUM(taille), 0) FROM documents").fetchone()
    dernier = conn.execute("SELECT * FROM scans WHERE fin IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    encours = conn.execute("SELECT debut FROM scans WHERE fin IS NULL ORDER BY id DESC LIMIT 1").fetchone()
    groupes = groupes_doublons(conn)
    rubriques = conn.execute("SELECT COUNT(DISTINCT rubrique) FROM documents").fetchone()[0]
    return {
        "documents": n,
        "taille": taille,
        "rubriques": rubriques,
        "racines": len(config.racines),
        "doublons": {"groupes": len(groupes), "recuperable": sum(g["recuperable"] for g in groupes)},
        "dernier_scan": dict(dernier) if dernier else None,
        "scan_en_cours": bool(encours and time.time() - encours["debut"] < SCAN_MAX_S),
        "lu_le": time.time(),
    }


def _compte(liste: list[dict]) -> dict:
    return {
        "en_attente": sum(1 for p in liste if p.get("statut", "proposee") == "proposee"),
        "validees": sum(1 for p in liste if p.get("statut") == "acceptee"),
    }


def outil_propositions(conn, config: Config, _args: dict) -> dict:
    from .classement import propositions_classement
    from .propositions import propositions_corbeille, propositions_renommage

    classement = propositions_classement(conn, config.racines)["propositions"]
    return {
        "classement": _compte(classement),
        "renommage": _compte(propositions_renommage(conn)),
        "corbeille": _compte(propositions_corbeille(conn)),
        "lu_le": time.time(),
    }


def outil_rechercher(conn, _config: Config, args: dict) -> dict:
    from .recherche import chercher

    q = str(args.get("q") or "").strip()
    limite = max(1, min(int(args.get("limite") or 30), 100))
    tri = "date" if args.get("tri") == "date" else "pertinence"
    if not q:
        return {"requete": q, "resultats": []}
    champs = ("id", "nom", "relatif", "racine", "rubrique", "extension", "taille", "date_doc", "date_source", "extrait")
    return {"requete": q, "resultats": [{k: r.get(k) for k in champs} for r in chercher(conn, q, limite, tri)]}


def outil_ouvrir(conn, _config: Config, args: dict) -> dict:
    row = conn.execute("SELECT chemin FROM documents WHERE id = ?", (int(args.get("id") or 0),)).fetchone()
    if not row or not Path(row["chemin"]).exists():
        raise ValueError("Fichier introuvable : il a peut-être été déplacé depuis le dernier inventaire.")
    cible = Path(row["chemin"])
    dossier = bool(args.get("dossier"))
    if sys.platform.startswith("win"):
        if dossier:
            subprocess.Popen(["explorer", "/select,", str(cible)])
        else:
            os.startfile(str(cible))  # type: ignore[attr-defined]
    else:
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([opener, str(cible.parent if dossier else cible)])
    return {"ouvert": cible.name, "dossier": dossier}


LECTURE = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
SANS_ARGS = {"type": "object", "properties": {}, "additionalProperties": False}

OUTILS = {
    "etat": {
        "fn": outil_etat,
        "description": "Chiffres de l'index de l'Archiviste : documents, taille, doublons, dernier inventaire.",
        "inputSchema": SANS_ARGS,
        "annotations": {"title": "État de l'index", **LECTURE},
    },
    "propositions": {
        "fn": outil_propositions,
        "description": "Nombre de propositions de classement, de renommage et de mise à la corbeille, en attente et validées.",
        "inputSchema": SANS_ARGS,
        "annotations": {"title": "Propositions", **LECTURE},
    },
    "rechercher": {
        "fn": outil_rechercher,
        "description": (
            "Cherche des documents dans l'index. Filtres possibles dans q : rubrique:Nom ext:pdf "
            "depuis:AAAA-MM-JJ jusqua:AAAA-MM-JJ -mot \"expression exacte\"."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "Mots-clés et filtres"},
                "limite": {"type": "integer", "minimum": 1, "maximum": 100, "default": 30},
                "tri": {"type": "string", "enum": ["pertinence", "date"], "default": "pertinence"},
            },
            "required": ["q"],
            "additionalProperties": False,
        },
        "annotations": {"title": "Rechercher", **LECTURE},
    },
    "ouvrir": {
        "fn": outil_ouvrir,
        "description": "Ouvre un document de l'index (ou son dossier dans l'Explorateur) sur ce poste. Ne modifie aucun fichier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "integer", "description": "Identifiant du document (champ id de rechercher)"},
                "dossier": {"type": "boolean", "default": False, "description": "Ouvrir le dossier plutôt que le fichier"},
            },
            "required": ["id"],
            "additionalProperties": False,
        },
        "annotations": {"title": "Ouvrir", "readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
    },
}


# ------------------------------------------------------------------ protocole

class Serveur:
    def __init__(self, config: Config | None = None):
        self.config = config or Config.depuis_env()
        self._conn = None

    @property
    def conn(self):
        if self._conn is None:
            self._conn = connecter(self.config.db_path)
        return self._conn

    def traiter(self, msg: dict) -> dict | None:
        """Répond à un message JSON-RPC ; None pour une notification."""
        methode, ident = msg.get("method"), msg.get("id")
        if ident is None:
            return None  # notifications (initialized, cancelled…) : rien à répondre
        try:
            resultat = self._methode(methode, msg.get("params") or {})
        except KeyError:
            return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"Méthode inconnue : {methode}"}}
        return {"jsonrpc": "2.0", "id": ident, "result": resultat}

    def _methode(self, methode: str, params: dict) -> dict:
        if methode == "initialize":
            return {
                "protocolVersion": params.get("protocolVersion") or VERSION_PROTOCOLE,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "archiviste", "title": "Archiviste", "version": "0.2.0"},
                "instructions": "Index des archives personnelles et professionnelles. Lecture seule : aucun fichier n'est déplacé ni supprimé.",
            }
        if methode == "ping":
            return {}
        if methode == "tools/list":
            return {"tools": [{"name": nom, **{k: v for k, v in o.items() if k != "fn"}} for nom, o in OUTILS.items()]}
        if methode == "tools/call":
            return self._appel(params.get("name"), params.get("arguments") or {})
        if methode in ("resources/list", "prompts/list"):
            return {methode.split("/")[0]: []}
        raise KeyError(methode)

    def _appel(self, nom: str, args: dict) -> dict:
        outil = OUTILS.get(nom)
        if not outil:
            return {"isError": True, "content": [{"type": "text", "text": f"Outil inconnu : {nom}"}]}
        try:
            donnees = outil["fn"](self.conn, self.config, args)
        except Exception as e:  # renvoyé à la console, sans arrêter le serveur
            return {"isError": True, "content": [{"type": "text", "text": str(e)}]}
        return {"content": [{"type": "text", "text": json.dumps(donnees, ensure_ascii=False)}], "structuredContent": donnees}


def main() -> int:
    charger_env()
    serveur = Serveur()
    entree = sys.stdin.buffer
    sortie = sys.stdout.buffer
    for ligne in entree:
        ligne = ligne.strip()
        if not ligne:
            continue
        try:
            msg = json.loads(ligne)
        except ValueError:
            reponse = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON illisible"}}
        else:
            reponse = serveur.traiter(msg) if isinstance(msg, dict) else None
        if reponse is not None:
            sortie.write(json.dumps(reponse, ensure_ascii=False).encode("utf-8") + b"\n")
            sortie.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
