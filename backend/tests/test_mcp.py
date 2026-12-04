"""Serveur MCP local : protocole stdio et outils en lecture seule."""

import json
import os
import subprocess
import sys
from pathlib import Path

from archiviste.config import Config
from archiviste.db import connecter
from archiviste.mcp_serveur import Serveur
from archiviste.scanner import scanner


def _index(tmp_path: Path) -> Config:
    racine = tmp_path / "ESPACE PRO"
    (racine / "[2] Missions").mkdir(parents=True)
    (racine / "[2] Missions" / "Contrat assurance 2024.txt").write_text("contrat assurance habitation", encoding="utf-8")
    (racine / "[2] Missions" / "Contrat assurance 2024 - Copie.txt").write_text("contrat assurance habitation", encoding="utf-8")
    config = Config(racines=[racine], db_path=tmp_path / "index.sqlite3")
    scanner(connecter(config.db_path), config.racines)
    return config


def appel(s: Serveur, nom: str, args: dict | None = None) -> dict:
    r = s.traiter({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": nom, "arguments": args or {}}})
    return r["result"]


def test_outils_lecture(tmp_path):
    s = Serveur(_index(tmp_path))
    init = s.traiter({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
    assert init["result"]["protocolVersion"] == "2025-03-26"
    assert s.traiter({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    outils = {o["name"]: o for o in s.traiter({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]}
    assert set(outils) == {"etat", "propositions", "rechercher", "ouvrir"}
    assert outils["etat"]["annotations"]["readOnlyHint"] is True

    etat = appel(s, "etat")["structuredContent"]
    assert etat["documents"] == 2 and etat["doublons"]["groupes"] == 1 and not etat["scan_en_cours"]
    trouve = appel(s, "rechercher", {"q": "assurance"})["structuredContent"]["resultats"]
    assert len(trouve) == 2 and "chemin" not in trouve[0]
    props = appel(s, "propositions")["structuredContent"]
    assert set(props) >= {"classement", "renommage", "corbeille"}
    assert appel(s, "ouvrir", {"id": 999})["isError"] is True
    assert s.traiter({"jsonrpc": "2.0", "id": 3, "method": "inconnue"})["error"]["code"] == -32601


def test_stdio(tmp_path):
    config = _index(tmp_path)
    env = {**os.environ, "ARCHIVISTE_DB": str(config.db_path), "ARCHIVISTE_RACINES": str(config.racines[0])}
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "etat", "arguments": {}}},
    ]
    p = subprocess.run([sys.executable, "-m", "archiviste", "mcp"], input="\n".join(json.dumps(m) for m in messages) + "\n",
                       capture_output=True, text=True, env=env, timeout=30, encoding="utf-8")
    lignes = [json.loads(l) for l in p.stdout.splitlines()]
    assert [l["id"] for l in lignes] == [1, 2]
    assert json.loads(lignes[1]["result"]["content"][0]["text"])["documents"] == 2
