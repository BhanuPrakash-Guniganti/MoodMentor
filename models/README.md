# MoodMentor Models

Large model weights and training checkpoints (`.safetensors`, `.pt`, `.pth`, `.bin`) are excluded from Git via `.gitignore`, while lightweight evaluation reports (`evaluation_report.json`, `evaluation_report_v2.json`, `benchmark_results.json`) are tracked for transparency and dashboard display.

## Placing the Local 7-Class DistilBERT Model

After cloning this repository, place your fine-tuned 7-class GoEmotions-Ekman checkpoint directory under:

- `models/distilbert-goemotions-v2/`

Required files inside `models/distilbert-goemotions-v2/`:
- `config.json` (7 Ekman classes: `anger`, `disgust`, `fear`, `joy`, `sadness`, `surprise`, `neutral`)
- `model.safetensors`
- `tokenizer.json`
- `tokenizer_config.json`
- `model_metadata.json` (optional metadata/validation summary read by Admin Model Monitoring)

Alternatively, prepare datasets and train a local DistilBERT v2 checkpoint using:
```powershell
python -m training.data_preparation
python -m training.train_distilbert --use-pos-weight
```

- **Important:** `model_loader.py` strictly validates the 7-class Ekman label contract on `models/distilbert-goemotions-v2/` and refuses to silently substitute a 6-class pretrained fallback when the 7-class model is expected.
- The optional secondary `bert` selector uses Hugging Face `bhadresh-savani/bert-base-uncased-emotion` (6 classes); no fine-tuned local 7-class BERT checkpoint is required or shipped.

