# MoodMentor Datasets

Large dataset files are excluded from Git via `.gitignore`. Use `training/data_preparation.py` to download, inspect, and create reproducible non-overlapping splits for the configured datasets.

## Supported Evaluation & Training Datasets

1. **GoEmotions** (`google-research-datasets/go_emotions`, simplified / raw)
   - Purpose: Multi-label emotion classification training, validation, and test evaluation.
   - License: Apache-2.0 (see Hugging Face dataset card).
2. **SemEval-2018 Task 1 (Affect in Tweets)** (`sem_eval_2018_task_1`, valence/polarity binary subset)
   - Purpose: Polarity accuracy evaluation on held-out binary sentiment subset.
   - Usage: Research/academic use per SemEval-2018 Task 1 terms.
3. **ISEAR (International Survey on Emotion Antecedents and Reactions)**
   - Purpose: Held-out cross-domain generalization evaluation only (never mixed into training).
   - Labels: `joy`, `fear`, `anger`, `sadness`, `disgust`, `shame`, `guilt`.

