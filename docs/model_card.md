# MoodMentor Model Card

## 1. Model Families & Default Configuration

MoodMentor exposes a unified inference interface (`predict_emotions(text, model_name) -> EmotionResult`) supporting two transformer architectures alongside **NLTK VADER** baseline polarity scoring:

- **DistilBERT (default, validated 7-class Ekman):** Local fine-tuned multi-label sigmoid checkpoint resolved at `models/distilbert-goemotions-v2/` (7 Ekman classes: `anger`, `disgust`, `fear`, `joy`, `sadness`, `surprise`, `neutral`), with strict validation of config/tokenizer/weights/7-label mapping (never silently substituting a 6-class fallback when the 7-class model is expected). `models/distilbert-goemotions-pilot/` is preserved as an earlier unweighted pilot artifact.
- **BERT (optional secondary selector):** `bhadresh-savani/bert-base-uncased-emotion` (6 classes: `sadness`, `joy`, `love`, `anger`, `fear`, `surprise`, pretrained Hugging Face checkpoint). No independently fine-tuned local 7-class BERT checkpoint is present in the repository.
- **Hardware & Runtime Inference:** CPU inference is supported and validated on Windows (`PyTorch CPU`); CUDA is unavailable on the validated development machine.

## 2. Datasets & Label Taxonomy

1. **GoEmotions (`google-research-datasets/go_emotions`, simplified, Apache-2.0)**
   - Official split sizes: `train = 43,410`, `validation = 5,426`, `test = 5,427`.
   - Mapped via Google Research's official Ekman mapping to 7 multi-label categories: `anger`, `disgust`, `fear`, `joy`, `sadness`, `surprise`, `neutral`.
2. **SemEval-2018 Task 1 (`vibhorag101/sem_eval_2018_task_1_english_cleaned_labels`, test split)**
   - Prepared held-out binary polarity subset: `2,678` entries (`1,196` positive, `1,482` negative). Never mixed into training.
3. **ISEAR (`dalopeza98/isear-cleaned-dataset`, held-out test split)**
   - Prepared held-out evaluation subset: `1,076` entries across overlapping Ekman emotions (`anger`, `disgust`, `fear`, `joy`, `sadness`). `shame` and `guilt` are excluded rather than arbitrarily remapped.

## 3. Measured Evaluation Results

Test environment: Windows 10/11 (`Python 3.11.9`, `PyTorch 2.15.0+cpu`, 12 CPU cores, no GPU). Full raw JSON output is saved in `models/evaluation_report.json`.

### 3.1 GoEmotions Test Subset (`n = 500`, `threshold = 0.30`)

Evaluated overlapping labels (`anger`, `fear`, `joy`, `sadness`, `surprise`):

| Model | Macro F1 | Micro F1 | Macro Precision | Macro Recall | Latency (ms/entry) |
|---|---:|---:|---:|---:|---:|
| DistilBERT (`bhadresh-savani/...`) | 0.3346 | 0.4395 | 0.3048 | 0.4816 | 17.69 ms |
| BERT (`bhadresh-savani/...`) | 0.3286 | 0.4526 | 0.3006 | 0.4670 | 33.75 ms |

Per-class F1 on DistilBERT: `joy` (0.5865, n=174), `sadness` (0.4000, n=34), `anger` (0.3614, n=72), `fear` (0.2222, n=13), `surprise` (0.1026, n=65).

**CPU Fine-Tuning Pilot (`training/train_distilbert.py`):**
- **Baseline pilot (`models/distilbert-goemotions-pilot/`):** `1,000` train / `300` val samples, 2 epochs, unweighted `BCEWithLogitsLoss`, `155.92s` on CPU -> `eval_micro_f1 = 0.4519`, `eval_macro_f1 = 0.1644`, `eval_exact_match_accuracy = 0.41`.
- **Improved class-weighted experiment (`models/distilbert-goemotions-v2/`, `--use-pos-weight`, `lr=4e-5`):** `2,500` train / `500` val samples, 3 epochs, `791.66s` on CPU -> validation `eval_macro_f1 = 0.4892`, `eval_micro_f1 = 0.5780`, `eval_macro_recall = 0.7516`. Evaluated on GoEmotions test (`n=500`, all 7 Ekman classes, `models/evaluation_report_v2.json`): `macro_f1 = 0.4830`, `micro_f1 = 0.5763`, `macro_recall = 0.7970` (`joy` `0.7014`, `neutral` `0.6696`, `anger` `0.5000`, `surprise` `0.4976`, `sadness` `0.3776`, `fear` `0.3529`, `disgust` `0.2817`).

### 3.2 SemEval-2018 Task 1 Binary Polarity (`n = 500` held-out test subset)

| Model | Polarity Accuracy | Macro F1 | Runtime (500 entries) |
|---|---:|---:|---:|
| NLTK VADER | 81.20% (0.8120) | 0.8119 | < 0.1 s |
| DistilBERT | 83.80% (0.8380) | 0.8364 | 9.505 s |
| BERT | 83.20% (0.8320) | 0.8307 | 19.285 s |

### 3.3 Held-Out ISEAR Cross-Domain Generalization (`n = 402` overlapping test entries)

| Model | Accuracy | Macro F1 | Anger F1 | Fear F1 | Joy F1 | Sadness F1 |
|---|---:|---:|---:|---:|---:|---:|
| DistilBERT | 64.93% | 0.6520 | 0.6489 | 0.7009 | 0.7065 | 0.5517 |
| BERT | 68.66% | 0.6899 | 0.6638 | 0.7727 | 0.7314 | 0.5917 |

## 4. Target Comparison & Error Analysis

- **Why the 82% GoEmotions Macro F1 and 90% SemEval targets were not met in this CPU environment:**
  1. The default Hugging Face models (`bhadresh-savani/*-emotion`) were trained on single-label 6-class `dair-ai/emotion` (which lacks `neutral` and `disgust`), so neutral Reddit comments in GoEmotions trigger false positives on `anger`/`joy`/`sadness`.
  2. Full 43,410-sample fine-tuning of BERT/DistilBERT for 3–5 epochs requires GPU acceleration; the 1,000-sample CPU pilot underfits rare Ekman classes (`fear`, `disgust`).
  3. The available SemEval-2018 Hugging Face Parquet mirror (`cleaned_labels`) has stopwords and punctuation stripped, which removes negation and intensifier cues critical to VADER and transformers.
- **Qualitative Error Patterns Observed:**
  - Sarcasm and dark humor in Reddit comments (e.g., `"I know you're joking..."` labeled `joy` in GoEmotions, predicted `anger`/`fear`).
  - Mixed empathy + distress statements (`"I'm sorry to hear that friend :("`) predicted as both `joy` and `sadness`.
  - Short slang or out-of-vocabulary tokens (`"foid"`, `"re-up lol"`).

## 5. Performance Benchmark (`scripts/benchmark.py`)

Measured on Windows 10/11 (`12 CPU cores`, `torch 2.15.0+cpu`, `distilbert`, `batch_size=32`):
- **500-entry full NLP + DistilBERT batch pipeline:** `8.6195s` (`58.01 entries/sec`; target `< 120s` met).
  - Preprocessing (`NLTK` + `spaCy`): `3.7535s`
  - VADER: `0.0774s`
  - DistilBERT batch inference: `4.7885s`
  - Process RSS memory: `416.36 MB` -> `863.96 MB`
- **API `/analyze` latency (25 requests, SQLite test DB):** `p50 = 55.06 ms`, `p95 = 60.16 ms`, `mean = 54.59 ms` (target `p95 < 500 ms` met).
