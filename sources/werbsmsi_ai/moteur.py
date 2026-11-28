# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Clients du moteur LLM.

- MoteurOllama  : API native d'Ollama (/api/chat, /api/embed), sortie contrainte
                  par schéma JSON (`format`), garde du modèle en mémoire (`keep_alive`).
- MoteurOpenAI  : API « chat completions » compatible OpenAI (llama.cpp
                  llama-server, vLLM), pour changer de moteur sans toucher au reste.
- MoteurSimule  : moteur déterministe sans modèle, pour les tests et le
                  développement sans matériel IA.

Le moteur n'écoute que sur 127.0.0.1 : seule la passerelle lui parle (roadmap §2.1).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
from typing import Iterator

import httpx


class ErreurMoteur(RuntimeError):
    pass


def _boucle_locale(url: str, autorises: tuple | list = ()) -> None:
    """Le moteur doit être local (127.0.0.1) ou un hôte explicitement déclaré (ex. service « moteur » du réseau Docker interne)."""
    hote = httpx.URL(url).host
    if hote not in ("127.0.0.1", "localhost", "::1", *autorises):
        raise ErreurMoteur(f"Moteur sur {hote} : seul un moteur local ou déclaré dans moteur.hotes_autorises est admis (roadmap §2.1).")


class Moteur:
    nom = "abstrait"

    def embed(self, textes: list[str]) -> list[list[float]]:
        raise NotImplementedError

    def chat(self, messages: list[dict], *, format: dict | None = None, outils: list[dict] | None = None,
             options: dict | None = None) -> dict:
        """Réponse complète : {"texte", "appels_outils", "stats"}."""
        texte, appels, stats = [], [], {}
        for ev in self.chat_flux(messages, format=format, outils=outils, options=options):
            if ev["type"] == "texte":
                texte.append(ev["texte"])
            elif ev["type"] == "outil":
                appels.append(ev["appel"])
            elif ev["type"] == "fin":
                stats = ev["stats"]
        return {"texte": "".join(texte), "appels_outils": appels, "stats": stats}

    def chat_flux(self, messages: list[dict], *, format: dict | None = None, outils: list[dict] | None = None,
                  options: dict | None = None) -> Iterator[dict]:
        raise NotImplementedError

    def modeles_installes(self) -> dict[str, str]:
        """{nom: empreinte} des modèles présents dans le moteur."""
        return {}

    def version(self) -> str:
        return "inconnue"


class MoteurOllama(Moteur):
    nom = "ollama"

    def __init__(self, url: str, modele_chat: str, modele_embedding: str, *, keep_alive: str = "30m",
                 num_ctx: int = 8192, temperature: float = 0.2, delai_s: float = 600, hotes_autorises=()):
        _boucle_locale(url, hotes_autorises)
        self.url = url.rstrip("/")
        self.modele_chat, self.modele_embedding = modele_chat, modele_embedding
        self.keep_alive, self.num_ctx, self.temperature = keep_alive, num_ctx, temperature
        self.client = httpx.Client(timeout=httpx.Timeout(delai_s, connect=5.0), trust_env=False)

    def _post(self, chemin: str, corps: dict) -> dict:
        try:
            r = self.client.post(self.url + chemin, json=corps)
        except httpx.HTTPError as e:
            raise ErreurMoteur(f"Moteur injoignable ({self.url}) : {e}") from e
        if r.status_code != 200:
            raise ErreurMoteur(f"Moteur {chemin} : HTTP {r.status_code} {r.text[:300]}")
        return r.json()

    def embed(self, textes: list[str]) -> list[list[float]]:
        if not textes:
            return []
        d = self._post("/api/embed", {"model": self.modele_embedding, "input": textes, "keep_alive": self.keep_alive})
        return d["embeddings"]

    def chat_flux(self, messages, *, format=None, outils=None, options=None):
        corps = {"model": self.modele_chat, "messages": messages, "stream": True, "keep_alive": self.keep_alive,
                 "options": {"temperature": self.temperature, "num_ctx": self.num_ctx, **(options or {})}}
        if format:
            corps["format"] = format          # sortie contrainte par grammaire (roadmap §14.2 n° 3)
        if outils:
            corps["tools"] = [{"type": "function", "function": {"name": o["name"], "description": o["description"],
                                                                 "parameters": o["inputSchema"]}} for o in outils]
        t0, ttft = time.perf_counter(), None
        try:
            with self.client.stream("POST", self.url + "/api/chat", json=corps) as r:
                if r.status_code != 200:
                    raise ErreurMoteur(f"Moteur /api/chat : HTTP {r.status_code} {r.read()[:300]!r}")
                for ligne in r.iter_lines():
                    if not ligne:
                        continue
                    d = json.loads(ligne)
                    if d.get("error"):
                        raise ErreurMoteur(d["error"])
                    msg = d.get("message") or {}
                    if msg.get("content"):
                        if ttft is None:
                            ttft = time.perf_counter() - t0
                        yield {"type": "texte", "texte": msg["content"]}
                    for tc in msg.get("tool_calls") or []:
                        f = tc.get("function") or {}
                        yield {"type": "outil", "appel": {"nom": f.get("name"), "arguments": f.get("arguments") or {}}}
                    if d.get("done"):
                        yield {"type": "fin", "stats": {
                            "premier_mot_s": round(ttft if ttft is not None else time.perf_counter() - t0, 3),
                            "total_s": round(time.perf_counter() - t0, 3),
                            "tokens_prompt": d.get("prompt_eval_count"),
                            "tokens_reponse": d.get("eval_count"),
                            "lecture_prompt_s": round((d.get("prompt_eval_duration") or 0) / 1e9, 3),
                            "debit_tok_s": round(d["eval_count"] / d["eval_duration"] * 1e9, 1)
                            if d.get("eval_count") and d.get("eval_duration") else None,
                            "chargement_s": round((d.get("load_duration") or 0) / 1e9, 3)}}
        except httpx.HTTPError as e:
            raise ErreurMoteur(f"Moteur injoignable ({self.url}) : {e}") from e

    def modeles_installes(self) -> dict[str, str]:
        try:
            r = self.client.get(self.url + "/api/tags")
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise ErreurMoteur(f"Moteur injoignable ({self.url}) : {e}") from e
        res = {}
        for m in r.json().get("models", []):
            res[m["name"]] = "sha256:" + m["digest"]
            if m["name"].endswith(":latest"):
                res[m["name"][:-7]] = "sha256:" + m["digest"]
        return res

    def version(self) -> str:
        try:
            return self.client.get(self.url + "/api/version").json().get("version", "inconnue")
        except httpx.HTTPError:
            return "injoignable"


class MoteurOpenAI(Moteur):
    """llama.cpp (llama-server) ou vLLM : API compatible OpenAI, en local uniquement."""
    nom = "openai"

    def __init__(self, url: str, modele_chat: str, modele_embedding: str, *, temperature: float = 0.2,
                 delai_s: float = 600, hotes_autorises=(), **_):
        _boucle_locale(url, hotes_autorises)
        self.url = url.rstrip("/")
        self.modele_chat, self.modele_embedding, self.temperature = modele_chat, modele_embedding, temperature
        self.client = httpx.Client(timeout=httpx.Timeout(delai_s, connect=5.0), trust_env=False)

    def embed(self, textes):
        if not textes:
            return []
        r = self.client.post(self.url + "/v1/embeddings", json={"model": self.modele_embedding, "input": textes})
        if r.status_code != 200:
            raise ErreurMoteur(f"Moteur /v1/embeddings : HTTP {r.status_code}")
        return [x["embedding"] for x in sorted(r.json()["data"], key=lambda x: x["index"])]

    def chat_flux(self, messages, *, format=None, outils=None, options=None):
        corps = {"model": self.modele_chat, "messages": messages, "stream": True, "temperature": self.temperature}
        if format:
            corps["response_format"] = {"type": "json_schema", "json_schema": {"name": "reponse", "schema": format}}
        if outils:
            corps["tools"] = [{"type": "function", "function": {"name": o["name"], "description": o["description"],
                                                                 "parameters": o["inputSchema"]}} for o in outils]
        t0, ttft, appels = time.perf_counter(), None, {}
        with self.client.stream("POST", self.url + "/v1/chat/completions", json=corps) as r:
            if r.status_code != 200:
                raise ErreurMoteur(f"Moteur /v1/chat/completions : HTTP {r.status_code}")
            for ligne in r.iter_lines():
                if not ligne.startswith("data: "):
                    continue
                donnee = ligne[6:]
                if donnee.strip() == "[DONE]":
                    break
                d = json.loads(donnee)
                delta = (d.get("choices") or [{}])[0].get("delta") or {}
                if delta.get("content"):
                    if ttft is None:
                        ttft = time.perf_counter() - t0
                    yield {"type": "texte", "texte": delta["content"]}
                for tc in delta.get("tool_calls") or []:
                    a = appels.setdefault(tc.get("index", 0), {"nom": "", "arguments": ""})
                    f = tc.get("function") or {}
                    a["nom"] += f.get("name") or ""
                    a["arguments"] += f.get("arguments") or ""
        for a in appels.values():
            try:
                args = json.loads(a["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {"__invalide__": a["arguments"]}
            yield {"type": "outil", "appel": {"nom": a["nom"], "arguments": args}}
        yield {"type": "fin", "stats": {"premier_mot_s": round(ttft or 0, 3), "total_s": round(time.perf_counter() - t0, 3)}}

    def version(self):
        return "openai-compatible"


class MoteurSimule(Moteur):
    """Moteur déterministe : embeddings par hachage de mots, réponse qui cite les passages reçus.

    Sert aux tests automatiques et au développement sans modèle. Il n'invente rien :
    il recopie la première phrase du premier passage et cite sa source.
    """
    nom = "simule"
    DIM = 256

    def __init__(self, *_, reponses_outils: list[dict] | None = None, regles_outils: list[dict] | None = None, **__):
        self.reponses_outils = list(reponses_outils or [])
        # Essais de bout en bout : {"si_contient": "…", "appel": {"nom", "arguments"}} — appel émis une fois par question
        self.regles_outils = list(regles_outils or [])
        self.appels: list[dict] = []

    def _regle(self, messages, outils):
        if not outils or not self.regles_outils or messages[-1].get("role") == "tool":
            return None
        q = re.search(r"<question>(.*?)</question>", messages[-1].get("content", ""), re.S)
        texte = (q.group(1) if q else "").lower()
        noms = {o["name"] for o in outils}
        return next((r["appel"] for r in self.regles_outils if r["si_contient"].lower() in texte and r["appel"]["nom"] in noms), None)

    def embed(self, textes):
        res = []
        for t in textes:
            v = [0.0] * self.DIM
            for mot in re.findall(r"\w{3,}", t.lower()):
                h = int(hashlib.sha256(mot.encode()).hexdigest()[:8], 16)
                v[h % self.DIM] += 1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            res.append([x / n for x in v])
        return res

    def chat_flux(self, messages, *, format=None, outils=None, options=None):
        self.appels.append({"messages": messages, "format": format, "outils": outils})
        t0 = time.perf_counter()
        regle = self._regle(messages, outils)
        if (outils and self.reponses_outils) or regle:
            yield {"type": "outil", "appel": self.reponses_outils.pop(0) if self.reponses_outils else regle}
            yield {"type": "fin", "stats": {"premier_mot_s": 0.0, "total_s": 0.0}}
            return
        dernier = messages[-1]["content"]
        if messages[-1].get("role") == "tool":
            # Après un outil : le simulé recopie le début du résultat (pour vérifier ce qui atteint la réponse)
            brut = re.sub(r"</?resultat_outil[^>]*>", "", dernier).strip()
            texte = f"Selon les données du portail : {brut[:300]}"
            for mot in re.findall(r"\S+\s*", texte):
                yield {"type": "texte", "texte": mot}
            yield {"type": "fin", "stats": {"premier_mot_s": 0.0, "total_s": round(time.perf_counter() - t0, 3)}}
            return
        if format:
            # Sortie contrainte : on renvoie un JSON conforme aux propriétés demandées
            q = re.search(r"<question>(.*?)</question>", dernier, re.S)
            texte = json.dumps({k: (q.group(1).strip() if q else "") for k in (format.get("properties") or {})},
                               ensure_ascii=False)
        else:
            m = re.search(r'<donnee[^>]*source="([^"]+)"[^>]*>\s*(.*?)</donnee>', dernier, re.S)
            if m:
                phrase = re.split(r"(?<=[.!?])\s", m.group(2).strip().split("\n\n")[-1])[0][:300]
                texte = f"{phrase} [{m.group(1)}]"
            else:
                texte = "Je ne trouve pas cette information dans la documentation."
        for mot in re.findall(r"\S+\s*", texte):
            yield {"type": "texte", "texte": mot}
        yield {"type": "fin", "stats": {"premier_mot_s": 0.0, "total_s": round(time.perf_counter() - t0, 3)}}

    def modeles_installes(self):
        return {}

    def version(self):
        return "simule"


def creer(cfg_moteur: dict) -> Moteur:
    t = cfg_moteur.get("type", "ollama")
    args = {k: cfg_moteur[k] for k in ("keep_alive", "num_ctx", "temperature", "delai_s", "hotes_autorises") if k in cfg_moteur}
    if t == "ollama":
        return MoteurOllama(cfg_moteur["url"], cfg_moteur["modele_chat"], cfg_moteur["modele_embedding"], **args)
    if t == "openai":
        return MoteurOpenAI(cfg_moteur["url"], cfg_moteur["modele_chat"], cfg_moteur["modele_embedding"], **args)
    if t == "simule":
        return MoteurSimule(regles_outils=cfg_moteur.get("regles_outils_essai"))
    raise ErreurMoteur(f"Type de moteur inconnu : {t}")
