
<div align="center">

---

## 📖 Índice

1. [¿Qué es Oráculo?](#-qué-es-oráculo)
2. [Ejemplo rápido](#-ejemplo-rápido)
3. [Cómo funciona](#-cómo-funciona)
4. [Datos](#-datos)
5. [Decisiones de diseño y resultados](#-decisiones-de-diseño-y-resultados)
6. [Estructura del repositorio](#-estructura-del-repositorio)
7. [Instalación](#-instalación)
8. [Uso](#-uso)
9. [Cómo reproducir el proyecto](#-cómo-reproducir-el-proyecto)
10. [Limitaciones conocidas](#-limitaciones-conocidas)
11. [Próximos pasos](#-próximos-pasos)
12. [Licencia](#-licencia)

---

## 🧙 ¿Qué es Oráculo?

Oráculo es un sistema de recomendación de libros de fantasía construido **solo con el contenido de los libros** (descripciones y etiquetas), sin necesidad de datos de usuarios.

El proyecto resuelve dos problemas encadenados:

1. **Etiquetar libros nuevos.** Parte del catálogo (los libros de test) no tiene etiquetas. Un clasificador multietiqueta las predice a partir de la descripción.
2. **Recomendar por similitud.** Cada libro se convierte en un vector (significado de la descripción + etiquetas) y se recomiendan los libros cuyos vectores se parecen más, ya sea a partir de uno o varios libros favoritos o a partir de una **frase libre**.

**Características**

- 🔎 **Búsqueda semántica por frase:** "un alienígena con poderes psíquicos llega a la Tierra" → libros de ciencia ficción con alienígenas.
- 🏷️ **234 etiquetas** (*magic*, *urban-fantasy*, *valkyrie*, *cosmic-horror*...) predichas con un ensamble TF-IDF + MLP.
- 📚 **Recomendación por libros favoritos**, con reordenación MMR para evitar listas de una sola saga.
- 📈 **Cada decisión técnica está justificada con una gráfica** y comparada con una referencia (azar, baseline o techo).
- 🧪 **Comparación de varias familias de modelos** con las mismas métricas y la misma partición de validación.

---

## ⚡ Ejemplo rápido

```python
from oraculo import Oraculo

o = Oraculo("model/")

o.buscar_por_frase(
    "urban fantasy about a female detective who hunts vampires "
    "and werewolves in modern day Chicago while hiding a magical secret"
)
```

Resultado: series como *The Dresden Files*, *Jane Yellowrock* o *The Hollows*, ordenadas de mayor a menor similitud.

> ⚠️ Las frases deben escribirse **en inglés**: el modelo de embeddings y las descripciones del catálogo están en inglés.

---

## 🧠 Cómo funciona

```mermaid
flowchart TD
    A[Descripción del libro] --> B[Embedding<br/>384 dim]
    A --> C[TF-IDF]
    B --> D[MLP<br/>384 → 1024 → 234]
    C --> E[Regresión logística<br/>1 por etiqueta]
    D --> F[Promedio 50/50<br/>probabilidades de etiquetas]
    E --> F
    F --> G["Vector del libro<br/>[embedding , w · etiquetas × IDF]"]
    B --> G
    G --> H[Similitud coseno]
    H --> I[Top-N ordenado]
    J[Frase del usuario] -->|mismo proceso<br/>que un libro nuevo| A
```

### 1. Representación del texto

| Técnica                                                                      | Qué aporta                                                     |
| ----------------------------------------------------------------------------- | --------------------------------------------------------------- |
| **Embeddings** (`all-MiniLM-L6-v2`)                                   | 384 números que capturan el *significado* de la descripción |
| **TF-IDF** (1-2 gramas, `min_df=3`, `max_df=0.8`, 200.000 columnas) | Capta las *palabras concretas* que delatan una etiqueta       |

### 2. Clasificador multietiqueta

Dos modelos que se complementan, promediados al 50/50:

- **TF-IDF + regresión logística** (`C=4`, `class_weight="balanced"`), un clasificador por etiqueta.
- **MLP sobre embeddings** (384 → 1024 → 234, ReLU, dropout 0,3, AdamW, lote de 256, 40 epochs, pérdida `BCEWithLogitsLoss`).

### 3. Vector del libro

```
vector = [ embedding (384) , w · etiquetas_ponderadas_por_IDF (234) ]   con w = 1,5
```

- Las etiquetas se ponderan por **IDF**: compartir una etiqueta rara (*valkyrie*) dice más que compartir una común (*fantasy*).
- Para los libros con etiquetas reales se usan estas; para los de test, las **probabilidades predichas** (sin binarizar).
- Todo se normaliza a longitud 1, de modo que la **similitud coseno** equivale a un producto punto.

### 4. Recomendación

- **Por libros favoritos:** se promedian sus vectores (perfil del usuario), se calcula la similitud con todo el catálogo y se aplica **MMR** (`lam=0.7`) sobre los 100 candidatos más parecidos.
- **Por frase:** la frase se trata como la descripción de un libro nuevo (embedding + etiquetas predichas) y el resultado se ordena directamente de mayor a menor similitud.
- Se identifican los libros por `work_id` (la obra) y no por `book_id` (una edición concreta).

---

## 🗂️ Datos

- **Fuente:** dataset de libros de Goodreads hasta 2017, subconjunto *fantasy & paranormal* (`goodreads_books_fantasy_paranormal.json.gz`), del [UCSD Book Graph](https://mengtingwan.github.io/data/goodreads.html).
- **Etiquetas:** casi 330.000 etiquetas originales, normalizadas, agrupadas y filtradas hasta **234 únicas**; unas 9 por libro de media. Se eliminaron los libros sin descripción.
- **Descripciones:** limpiadas (`descripcion_limpia`).

| Archivo                                                 | Contenido                                                                      |
| ------------------------------------------------------- | ------------------------------------------------------------------------------ |
| `src/data/goodreads_books_fantasy_paranormal.json.gz` | Datos originales                                                               |
| `src/data/X_train_completo.csv`                       | Libros con descripción y etiquetas (se divide en entrenamiento y validación) |
| `src/data/X_test_sinEtiquetas.csv`                    | 994 libros sin etiquetas (se predicen)                                         |

| Conjunto              | Libros | Contenido                                                       |
| --------------------- | ------ | --------------------------------------------------------------- |
| Entrenamiento interno | 65.035 | Descripción y etiquetas reales                                 |
| Validación           | 16.260 | Descripción y etiquetas reales (para decidir hiperparámetros) |
| Test                  | 994    | Descripción, **sin etiquetas**                           |

Reglas aplicadas:

- Ningún `work_id` se comparte entre train y test, y no hay `work_id` repetidos dentro de train (evita fugas de información entre ediciones de la misma obra).
- El vectorizador TF-IDF de **pruebas** se ajusta solo con train; el **final** se ajusta con train + validación.

> Los archivos de datos y modelos pueden ser demasiado grandes para GitHub. Consulta [Instalación](#-instalación) para ver cómo obtenerlos o regenerarlos.

---

## 📊 Decisiones de diseño y resultados

La memoria completa, con la lógica de cada decisión explicada paso a paso, está en [`src/memoria.md`](src/memoria.md). Resumen:

### Etiquetas: se mantienen las 234

Se entrenó un MLP con todas las etiquetas y se midió el **AP (Average Precision)** de cada una frente al azar.

- Casi todas, incluso las más raras, quedan muy por encima del azar.
- **La frecuencia no predice si una etiqueta se aprende bien; el tipo de etiqueta sí:** las temáticas (*banshee*, AP 0,71; *photography*, 0,66) se predicen bien, las vagas o de estilo (*evil*, *epistolary*, *dark-humor*) mal.
- Con pocos positivos en validación (<10) el AP es poco fiable.

### Comparación de modelos

Misma partición de validación y mismas métricas para todos. **Precision@8** (de las 8 etiquetas más probables, qué fracción acierta) y **mAP** (AP medio por etiqueta, donde cuentan igual las raras):

| Familia                | Modelo                                              | p@8             | mAP             |
| ---------------------- | --------------------------------------------------- | --------------- | --------------- |
| Referencia             | Azar                                                | ≈ 0,04         | —              |
| Referencia             | Baseline de frecuencia (siempre las 8 más comunes) | ≈ 0,44         | —              |
| Embeddings             | Logística sobre embeddings (C=4)                   | ≈ 0,24         | —              |
| Embeddings             | Logística sobre embeddings (C=50)                  | 0,231           | 0,183           |
| Vecinos                | k vecinos sobre embeddings (k=30)                   | 0,545           | 0,247           |
| Palabras               | TF-IDF + logística (C=4)                           | 0,555           | 0,303           |
| Red neuronal           | MLP sobre embeddings                                | ≈ 0,561        | ≈ 0,245        |
| **Combinación** | **Promedio TF-IDF + MLP**                     | **0,586** | **0,313** |

*Azar, baseline y MLP son valores aproximados leídos de gráficas; el resto son exactos.*

- Cuatro modelos distintos quedan en una banda estrecha (0,545-0,561), lo que sugiere que el límite lo marcan los datos (etiquetas ruidosas) más que el modelo.
- **El promedio gana en todo el rango de k** y en la curva precisión-recall: el MLP acierta mejor las etiquetas más obvias y TF-IDF las difíciles, y juntos cubren ambos casos.
- La logística sobre embeddings falla incluso con C alto; la causa no está confirmada.

### Hiperparámetros

| Decisión                       | Valor          | Evidencia                                                                                               |
| ------------------------------- | -------------- | ------------------------------------------------------------------------------------------------------- |
| Epochs del MLP                  | **40**   | La loss de validación toca fondo en la epoch 35; p@8 se aplana desde ≈ 25; el mAP gana hasta ≈ 45-50 |
| `C` de la logística (TF-IDF) | **4**    | p@8 del promedio: 0,5864 (C=4) → 0,5844 (C=10) → 0,5823 (C=20)                                        |
| Umbral                          | **0,40** | Pico del micro F1 (0,587) y ≈ 9 etiquetas por libro, igual que las reales                              |
| Peso `w`                      | **1,5**  | El Jaccard@10 se aplana desde `w = 1,5`                                                               |

### Calidad del recomendador (Jaccard@10 con etiquetas reales)

| w                     | Jaccard@10 realista | Techo (etiquetas reales en la consulta) |
| --------------------- | ------------------- | --------------------------------------- |
| 0 (solo descripción) | 0,252               | 0,252                                   |
| 1                     | 0,347               | 0,562                                   |
| **1,5**         | **0,353**     | 0,589                                   |
| 4                     | 0,352               | 0,600                                   |
| *Azar*              | *0,133*           |                                         |

El recomendador es **≈ 2,6 veces mejor que el azar**. La brecha con el techo indica que **mejorar las etiquetas predichas es la palanca más fuerte** para mejorar las recomendaciones.

### Prueba cualitativa con frases (top-10)

| Frase                               | Libros de test en el top-10 | Valoración                                 |
| ----------------------------------- | --------------------------- | ------------------------------------------- |
| Fantasía urbana                    | 0                           | Excelente                                   |
| Romance paranormal                  | 1                           | Muy buena                                   |
| Juvenil (escuela de magia)          | 2                           | Buena                                       |
| Steampunk con atraco                | 1                           | Aceptable                                   |
| Frase corta ("dragons and knights") | 2                           | Razonable                                   |
| Fantasía épica                    | 7                           | Mezclada (sesgo residual, ver limitaciones) |

---

## 📁 Estructura del repositorio

```text
proyecto-oraculo/
├── README.md
├── requirements.txt
└── src/
    ├── data/
    │   ├── goodreads_books_fantasy_paranormal.json.gz   # datos originales
    │   ├── X_train_completo.csv                         # libros con etiquetas
    │   └── X_test_sinEtiquetas.csv                      # 994 libros sin etiquetas
    ├── image/
    │   └── memoria/                                     # gráficas de la memoria
    ├── model/                                           # modelos y catálogo guardados
    ├── notebooks/
    │   ├── files/                                       # archivos auxiliares
    │   ├── 1_eda.ipynb                                  # análisis exploratorio
    │   ├── 2_feature_engineering.ipynb                  # limpieza de etiquetas y descripciones
    │   ├── 3_ml_.ipynb                                  # modelos y decisiones
    │   └── 3_ml_borrador.ipynb                          # borrador
    ├── memoria.md                                       # memoria detallada del proyecto
    ├── oraculo.ipynb                                    # demo del recomendador
    └── oraculo.py                                       # módulo reutilizable (clase Oraculo)
```

| Elemento                                      | Qué contiene                                                                                                                                                   |
| --------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `src/notebooks/1_eda.ipynb`                 | Exploración de los datos                                                                                                                                       |
| `src/notebooks/2_feature_engineering.ipynb` | Normalización de las 330.000 etiquetas hasta 234, limpieza de descripciones                                                                                    |
| `src/notebooks/3_ml_.ipynb`                 | Clasificador, comparación de modelos y gráficas de decisión                                                                                                  |
| `src/oraculo.py`                            | Clase `Oraculo`: carga el modelo y ofrece `buscar`, `recomendar` y `buscar_por_frase`                                                                   |
| `src/oraculo.ipynb`                         | Ejemplos de uso del recomendador                                                                                                                                |
| `src/model/`                                | `tfidf_f.joblib`, `clf_final.joblib`, `mlb_full.joblib`, `mlp_pesos.pt`, `E_all.npy`, `T_all.npy`, `idf.npy`, `df_all.parquet`, `config.json` |

---

## 🛠️ Instalación

```bash
git clone https://github.com/alexadodu/proyecto-oraculo.git
cd proyecto-oraculo

python -m venv .venv
source .venv/bin/activate        # En Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

`requirements.txt`:

```text
numpy
pandas
scipy
scikit-learn
torch
sentence-transformers
joblib
matplotlib
pyarrow
jupyter
```

**Datos y modelos.** Colócalos en `src/data/` y `src/model/`. Si no están incluidos en el repositorio:

- Descarga el dataset original desde el [UCSD Book Graph](https://mengtingwan.github.io/data/goodreads.html) y ejecuta los notebooks `1` y `2` para generar los CSV.
- Ejecuta `3_ml_.ipynb` para entrenar y guardar el modelo en `src/model/`.

> El cálculo de embeddings para ~82.000 descripciones tarda entre 10 y 20 minutos en CPU. Se guardan en `.npy` para no repetirlo.

---

## 🚀 Uso

Ejecuta desde la carpeta `src/` (o añade `src/` al `sys.path`).

```python
from oraculo import Oraculo

o = Oraculo("model/")              # carga el modelo y el catálogo (unos segundos)
```

### 1. Recomendar a partir de libros favoritos

```python
o.buscar("mistborn")                         # obtener el work_id
o.recomendar([66322], n=10, lam=0.7)         # uno o varios work_id
```

- `lam = 1` devuelve solo los más parecidos; valores menores dan más variedad.

### 2. Recomendar a partir de una frase

```python
o.buscar_por_frase(
    "young adult story about a teenage girl who attends a secret school "
    "for magic and uncovers a conspiracy among the teachers",
    n=10,
    penaliza_test=0.05,
)
```

La función imprime también las **etiquetas deducidas** de tu frase: sirven de control. Si no tienen relación con lo que pediste, la frase es demasiado corta o ambigua.

### Consejos

- Escribe en **inglés** y con forma de **sinopsis**; los modelos se entrenaron con descripciones de unas 140 palabras.
- Si la descripción del catálogo pasó por una limpieza fuerte (minúsculas, lematizado...), aplica la misma limpieza a tu frase.
- Desde un notebook dentro de `src/notebooks/`, añade antes `import sys; sys.path.append("..")`.

---

## 🔁 Cómo reproducir el proyecto

| Paso | Notebook                        | Resultado                                                   |
| ---- | ------------------------------- | ----------------------------------------------------------- |
| 1    | `1_eda.ipynb`                 | Comprensión de los datos                                   |
| 2    | `2_feature_engineering.ipynb` | `X_train_completo.csv` y `X_test_sinEtiquetas.csv`      |
| 3    | `3_ml_.ipynb`                 | Modelos entrenados, gráficas de decisión y `src/model/` |
| 4    | `oraculo.ipynb`               | Recomendaciones                                             |

---

## ⚠️ Limitaciones conocidas

1. **Sin evaluación con usuarios reales.** El Jaccard mide solapamiento de etiquetas, no si una recomendación gusta. La revisión de la búsqueda por frase fue manual, con pocas consultas.
2. **Comparación de modelos limitada.** Se compararon cuatro familias (logística sobre palabras, red neuronal, k vecinos, logística sobre embeddings) y su combinación. No se probaron SVM, árboles ni fine-tuning de un transformer.
3. **Una sola partición de validación.** Se midió el ruido por semilla (≈ 0,0004 en p@8), pero no el de cambiar de partición, así que diferencias de 0,01 entre modelos no son concluyentes.
4. **Train y test se representan distinto** (etiquetas reales frente a predichas), lo que favorece algo a los libros de test. Se mitiga con probabilidades suaves y una penalización de 0,05 en la búsqueda por frase; el valor es empírico, no calibrado.
5. **El test no parece una muestra aleatoria:** tiene proporcionalmente muchos libros de fantasía épica (8,5 % de los épicos, frente al 1,2 % del catálogo) y recibe menos etiquetas predichas por libro (≈ 6 frente a ≈ 9 con el umbral de 0,40).
6. **Solo inglés** y solo fantasía: aunque se pida otro género, solo aparecen los libros del catálogo más cercanos.
7. **Catálogo hasta 2017.**

---

## 🗺️ Próximos pasos

- [X] Guardar el pipeline y empaquetarlo en un módulo reutilizable (`oraculo.py`).
- [ ] Comparar más familias de modelos (SVM lineal, árboles, fine-tuning) y probar un promedio con tres modelos.
- [ ] Evaluar con varias particiones de validación (validación cruzada).
- [ ] Probar embeddings más potentes (`all-mpnet-base-v2`, `bge`, `e5`).
- [ ] Predicciones fuera de muestra para todo el catálogo, para eliminar la penalización manual.
- [ ] Interfaz web con Gradio o Streamlit (búsqueda por frase y biblioteca personal).
- [ ] Híbrido con filtrado colaborativo si se consiguen interacciones usuario-libro.

---

## 📜 Licencia

<!-- Elige una licencia, por ejemplo MIT, y añade el archivo LICENSE en la raíz -->

Distribuido bajo la licencia **MIT**. Consulta el archivo `LICENSE` para más información.

> Los datos proceden del UCSD Book Graph y están sujetos a sus propios términos de uso; consulta la página del dataset antes de redistribuirlos.

---

<div align="center">
