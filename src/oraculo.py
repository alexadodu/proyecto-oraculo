"""Oráculo: recomendador de libros de fantasía basado en contenido."""
import json
import joblib
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity


class Oraculo:
    def __init__(self, carpeta="modelo_recomendador/"):
        if not carpeta.endswith("/"):
            carpeta += "/"

        # --- Parámetros decididos en el entrenamiento ---
        with open(carpeta + "config.json") as f:
            cfg = json.load(f)
        self.W = cfg["W"]                                # peso de las etiquetas (1.5)

        # --- Modelos que predicen etiquetas (para frases o libros nuevos) ---
        self.tfidf = joblib.load(carpeta + "tfidf_f.joblib")
        self.clf = joblib.load(carpeta + "clf_final.joblib")
        self.mlb = joblib.load(carpeta + "mlb_full.joblib")

        n_etiquetas = len(self.mlb.classes_)
        self.mlp = nn.Sequential(
            nn.Linear(384, 1024), nn.ReLU(), nn.Dropout(0.3),
            nn.Linear(1024, n_etiquetas),
        )
        self.mlp.load_state_dict(torch.load(carpeta + "mlp_pesos.pt"))
        self.mlp.eval()                                  # apaga el dropout

        # Mismo modelo de embeddings con el que se calcularon los del catálogo
        self.st = SentenceTransformer(cfg["modelo_embeddings"])

        # --- Catálogo ---
        self.df = pd.read_parquet(carpeta + "df_all.parquet").reset_index(drop=True)
        self.E = np.load(carpeta + "E_all.npy")          # embeddings (ya normalizados)
        self.T = np.load(carpeta + "T_all.npy")          # etiquetas × IDF (ya normalizadas)
        self.idf = np.load(carpeta + "idf.npy")
        self.V = self._construir(self.W)                 # matriz del catálogo
        self.fila_de = {str(w): i for i, w in enumerate(self.df["work_id"])}
        self.es_test = (self.df["origen"] == "test").values

    # ------------------------------------------------------------------
    # Funciones internas
    # ------------------------------------------------------------------
    def _construir(self, w):
        """Pega embedding + etiquetas (peso w) y normaliza cada libro a longitud 1."""
        V = np.hstack([self.E, w * self.T])
        return V / np.linalg.norm(V, axis=1, keepdims=True)

    def _bloque_etiquetas(self, P):
        """Probabilidades -> ponderadas por IDF y normalizadas (igual que el catálogo)."""
        T = P * self.idf
        return (T / (np.linalg.norm(T, axis=1, keepdims=True) + 1e-9)).astype(np.float32)

    # ------------------------------------------------------------------
    # Funciones públicas
    # ------------------------------------------------------------------
    def buscar(self, texto, n=15):
        """Busca libros por título y devuelve su work_id."""
        m = self.df["title"].str.contains(texto, case=False, na=False, regex=False)
        return self.df.loc[m, ["work_id", "title", "origen"]].head(n)

    def recomendar(self, work_ids, n=10, lam=0.7, pool=100):
        """Recomienda a partir de uno o varios libros (work_id).
        lam: 1 = solo los más parecidos; menor = más variedad (MMR)."""
        idx = [self.fila_de[str(w)] for w in work_ids]
        q = self.V[idx].mean(axis=0, keepdims=True)      # perfil = media de favoritos
        sims = cosine_similarity(self.V, q).ravel()
        sims[idx] = -1                                    # no recomendar los de entrada

        cand = np.argsort(-sims)[:pool]
        elegidos = [cand[0]]
        while len(elegidos) < n:
            redundancia = cosine_similarity(self.V[cand], self.V[elegidos]).max(axis=1)
            score = lam * sims[cand] - (1 - lam) * redundancia
            score[np.isin(cand, elegidos)] = -np.inf
            elegidos.append(cand[np.argmax(score)])

        out = self.df.iloc[elegidos][["work_id", "title", "origen"]].copy()
        out["similitud"] = sims[elegidos].round(3)
        return out.reset_index(drop=True)

    def buscar_por_frase(self, frase, n=10, penaliza_test=0.05, mostrar_etiquetas=True):
        """Libros más parecidos a una frase (en INGLÉS), de mayor a menor similitud."""
        e = self.st.encode([frase], normalize_embeddings=True).astype(np.float32)

        p_tfidf = self.clf.predict_proba(self.tfidf.transform([frase]))
        with torch.no_grad():
            p_mlp = torch.sigmoid(self.mlp(torch.tensor(e))).numpy()
        p = ((p_tfidf + p_mlp) / 2).astype(np.float32)

        q = np.hstack([e, self.W * self._bloque_etiquetas(p)])
        q = q / np.linalg.norm(q)

        sims = cosine_similarity(self.V, q).ravel()
        sims = sims - penaliza_test * self.es_test        # ajuste por el sesgo hacia test
        top = np.argsort(-sims)[:n]

        if mostrar_etiquetas:
            mejores = np.argsort(-p[0])[:8]
            print("Etiquetas deducidas:",
                  [(self.mlb.classes_[i], round(float(p[0, i]), 2)) for i in mejores])

        # out = self.df.iloc[top][["work_id", "title", "origen"]].copy()
        out = self.df.iloc[top][["work_id", "title"]].copy()
        out["similitud"] = sims[top].round(3)
        return out.reset_index(drop=True)