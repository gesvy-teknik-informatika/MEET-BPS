#!/usr/bin/env python3
"""
Evaluasi WER (Word Error Rate) & ROUGE untuk Sistem Meeting Notulensi
=====================================================================
Script standalone untuk mengevaluasi:
  - STT: Akurasi transkripsi Whisper (faster-whisper)
  - NLP: Kualitas notulensi/summary (DeepSeek)

Cara pakai:
  1. Pastikan Whisper Server running (localhost:8001)
  2. Siapkan ground truth:
     - Format JSON: ground_truth/samples.json
     - Format Common Voice TSV: ground_truth/validated.tsv
  3. Jalankan:
     python evaluate.py --format json [--samples PATH]
     python evaluate.py --format tsv [--limit 100] [--audio-dir PATH]
"""

import os
import sys
import csv
import json
import random
import argparse
import logging
import requests
from datetime import datetime
from pathlib import Path

# ============================================
# LOGGING
# ============================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# ============================================
# LOAD ENV
# ============================================
def load_env():
    """Load .env file from whisper_server or parent directory."""
    env_paths = [
        Path(__file__).parent.parent / ".env",
        Path(__file__).parent / ".env",
        Path(".env"),
    ]
    for env_path in env_paths:
        if env_path.exists():
            logger.info(f"Loading env from: {env_path}")
            with open(env_path, "r") as f:
                for line in f:
                    line = line.strip()
                    if line and "=" in line and not line.startswith("#"):
                        k, v = line.split("=", 1)
                        os.environ.setdefault(k.strip(), v.strip())
            return
    logger.warning("No .env file found, using environment variables")


# ============================================
# KONFIGURASI
# ============================================
class Config:
    # Whisper Server
    WHISPER_URL = os.getenv("WHISPER_URL", "http://127.0.0.1:8001/transcribe")

    # DeepSeek API
    DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
    DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")

    # Defaults
    WHISPER_LANGUAGE = os.getenv("WHISPER_LANGUAGE", "id")
    TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "600"))


# ============================================
# DEEPSEEK PROMPT (Sama dengan Laravel)
# ============================================
DEEPSEEK_SYSTEM_PROMPT = """Kamu adalah sekretaris dan pembuat notulensi rapat profesional yang sangat teliti dan detail. Tugasmu adalah menganalisis transkrip percakapan rapat dalam bahasa Indonesia dan menyusun notulensi yang lengkap, terstruktur, dan informatif.
Keluarkan hasil analisis dalam format JSON murni tanpa markdown seperti ```json atau tanda kutip tambahan. Respons harus berupa JSON valid yang bisa langsung diparse dengan json_decode.

Struktur JSON yang WAJIB kamu ikuti:
{
  "ringkasan": "Ringkasan eksekutif yang DETAIL dan PANJANG (minimal 3 paragraf). Jelaskan jalannya rapat secara kronologis: apa yang dibahas di awal, poin-poin penting diskusi, argumen yang muncul, kesimpulan di akhir rapat. Tulis dengan naratif yang mengalir dan informatif, jangan hanya bullet points. Minimal 10-15 kalimat.",
  "topik_dibahas": [
    "Deskripsi topik ke-1 secara detail, jelaskan latar belakang, diskusi yang terjadi, dan hasil pembahasannya (minimal 2-3 kalimat per topik).",
    "Deskripsi topik ke-2 secara detail..."
  ],
  "keputusan": [
    "Keputusan ke-1: jelaskan apa yang diputuskan, siapa yang mengusulkan, dan apa alasannya (minimal 2 kalimat per keputusan).",
    "Keputusan ke-2..."
  ],
  "action_items": [
    {
      "task": "Jelaskan tugas secara detail: apa yang harus dikerjakan, bagaimana cara mengerjakannya, dan apa target yang ingin dicapai.",
      "pic": "Nama orang atau tim yang bertanggung jawab (isi '-' jika tidak disebutkan)",
      "deadline": "Batas waktu pengerjaan tugas (isi '-' jika tidak disebutkan)"
    }
  ],
  "risiko_catatan": [
    "Jelaskan risiko, kendala, atau catatan penting secara detail: apa masalahnya, bagaimana dampaknya, dan solusi yang diusulkan (minimal 2 kalimat per catatan).",
    "Risiko/catatan ke-2..."
  ]
}

PENTING: Setiap field harus diisi dengan konten yang DETAIL dan PANJANG. Jangan menulis ringkasan pendek. Tulis minimal 3 paragraf untuk ringkasan. Setiap topik, keputusan, dan catatan harus dijelaskan secara mendalam."""


# ============================================
# FUNGSI: Load Ground Truth (JSON)
# ============================================
def load_ground_truth_json(samples_path: str) -> list:
    """
    Load samples.json (ground truth).
    Format: [{"audio_path": "...", "reference_transcript": "...", "reference_summary": "..."}]
    """
    path = Path(samples_path)
    if not path.exists():
        raise FileNotFoundError(f"Ground truth file tidak ditemukan: {path}")

    with open(path, "r", encoding="utf-8") as f:
        samples = json.load(f)

    if not isinstance(samples, list) or len(samples) == 0:
        raise ValueError("samples.json harus berupa array non-kosong")

    # Validate required fields
    for i, sample in enumerate(samples):
        for field in ["audio_path", "reference_transcript"]:
            if field not in sample:
                raise ValueError(f"Sample {i} missing field: {field}")

    logger.info(f"Loaded {len(samples)} samples from {path}")
    return samples


# ============================================
# FUNGSI: Load Ground Truth (Common Voice TSV)
# ============================================
def resolve_tsv_path(samples_path: str = None, split: str = "test") -> Path:
    """Resolve absolute or relative path to Common Voice TSV file."""
    base_eval_dir = Path(__file__).parent

    if samples_path:
        p = Path(samples_path)
        if p.exists():
            return p
        if (base_eval_dir / samples_path).exists():
            return base_eval_dir / samples_path
        if (base_eval_dir / "ground_truth" / samples_path).exists():
            return base_eval_dir / "ground_truth" / samples_path
        if (base_eval_dir / "ground_truth" / "id" / samples_path).exists():
            return base_eval_dir / "ground_truth" / "id" / samples_path
        raise FileNotFoundError(f"TSV file tidak ditemukan di: {samples_path}")

    split_filename = f"{split}.tsv" if not split.endswith(".tsv") else split
    candidates = [
        base_eval_dir / "ground_truth" / "id" / split_filename,
        base_eval_dir / "ground_truth" / split_filename,
        base_eval_dir / split_filename,
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate

    raise FileNotFoundError(f"Tidak dapat menemukan TSV untuk split '{split}'. Checked: {candidates}")


def find_audio_clip(filename: str, tsv_dir: Path, audio_dir: str = None) -> str:
    """Mencari path absolut file audio clip .mp3."""
    base_eval_dir = Path(__file__).parent

    candidates = []
    if audio_dir:
        candidates.append(Path(audio_dir) / filename)

    candidates.extend([
        tsv_dir / "clips" / filename,
        tsv_dir.parent / "clips" / filename,
        base_eval_dir / "ground_truth" / "id" / "clips" / filename,
        base_eval_dir / "ground_truth" / "clips" / filename,
    ])

    for c in candidates:
        if c.exists():
            return str(c)

    return str(candidates[0])


def load_ground_truth_tsv(
    tsv_path: str = None,
    split: str = "test",
    audio_dir: str = None,
    limit: int = 100,
    random_seed: int = 42,
    only_existing_clips: bool = True,
) -> list:
    """
    Load Common Voice TSV dataset dengan sampling clip.

    Args:
        tsv_path: Path opsional ke file TSV
        split: Split dataset jika tsv_path None ('test', 'dev', 'validated')
        audio_dir: Folder khusus klip audio
        limit: Batasi jumlah sample (default: 100 klip untuk efisiensi evaluasi)
        random_seed: Random seed untuk reproducible sampling
        only_existing_clips: Hanya pilih klip yang file mp3 nya tersedia di disk

    Returns:
        [{"audio_filename": "...", "audio_path": "...", "reference_transcript": "...", "reference_summary": ""}]
    """
    resolved_path = resolve_tsv_path(tsv_path, split)
    logger.info(f"Loading TSV ground truth from: {resolved_path}")

    samples = []
    with open(resolved_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            audio_filename = row.get("path", "").strip()
            sentence = row.get("sentence", "").strip()

            if not audio_filename or not sentence:
                continue

            clip_path = find_audio_clip(audio_filename, resolved_path.parent, audio_dir)

            if only_existing_clips and not os.path.exists(clip_path):
                continue

            samples.append({
                "audio_filename": audio_filename,
                "audio_path": clip_path,
                "reference_transcript": sentence,
                "reference_summary": "",
            })

    if not samples:
        if only_existing_clips:
            logger.warning("Tidak ada clip audio yang cocok ditemukan di disk, mencoba tanpa filter eksistensi file...")
            return load_ground_truth_tsv(tsv_path, split, audio_dir, limit, random_seed, only_existing_clips=False)
        raise ValueError(f"Tidak ada sample valid di TSV file: {resolved_path}")

    logger.info(f"Loaded {len(samples)} valid clip samples from dataset")

    # Random sampling
    if limit and limit > 0 and limit < len(samples):
        random.seed(random_seed)
        samples = random.sample(samples, limit)
        logger.info(f"Sampled {limit} clips from total {len(samples)} (seed={random_seed})")

    return samples



# ============================================
# FUNGSI: Transkripsi via Whisper Server
# ============================================
def transcribe_audio(audio_path: str) -> dict:
    """
    Kirim audio ke Whisper Server (localhost:8001/transcribe).
    Returns: {"text": "hasil transkripsi", "model": "faster-whisper"}
    """
    if not os.path.isfile(audio_path):
        raise FileNotFoundError(f"Audio file tidak ditemukan: {audio_path}")

    filename = os.path.basename(audio_path)
    logger.info(f"Transcribing: {filename}")

    with open(audio_path, "rb") as f:
        response = requests.post(
            Config.WHISPER_URL,
            files={"file": (filename, f, "audio/mpeg")},
            timeout=Config.TIMEOUT,
        )

    if response.status_code != 200:
        raise RuntimeError(
            f"Whisper Server error {response.status_code}: {response.text}"
        )

    data = response.json()
    text = data.get("text", "").strip()

    if not text:
        logger.warning(f"Transkripsi kosong untuk: {filename}")

    return {
        "text": text,
        "model": "faster-whisper",
        "whisper_url": Config.WHISPER_URL,
    }


# ============================================
# FUNGSI: Summarization via DeepSeek
# ============================================
def summarize_text(transcript: str) -> dict:
    """
    Kirim transcript ke DeepSeek API untuk generate notulensi.
    Returns: {"ringkasan": "...", "structured": {...}, "model": "deepseek-chat"}
    """
    if not Config.DEEPSEEK_API_KEY:
        raise RuntimeError("DEEPSEEK_API_KEY belum diset di .env")

    if not transcript.strip():
        raise ValueError("Transcript kosong, tidak bisa di-summarize")

    logger.info(f"Summarizing via DeepSeek ({len(transcript)} chars)...")

    response = requests.post(
        f"{Config.DEEPSEEK_BASE_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {Config.DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": Config.DEEPSEEK_MODEL,
            "max_tokens": 4096,
            "messages": [
                {"role": "system", "content": DEEPSEEK_SYSTEM_PROMPT},
                {"role": "user", "content": transcript},
            ],
        },
        timeout=Config.TIMEOUT,
    )

    if response.status_code != 200:
        raise RuntimeError(
            f"DeepSeek API error {response.status_code}: {response.text}"
        )

    data = response.json()
    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")

    # Parse JSON
    try:
        structured = json.loads(content)
    except json.JSONDecodeError:
        logger.warning("DeepSeek response bukan JSON valid, menggunakan raw text")
        structured = {"ringkasan": content}

    return {
        "ringkasan": structured.get("ringkasan", ""),
        "structured": structured,
        "model": Config.DEEPSEEK_MODEL,
    }


# ============================================
# FUNGSI: Hitung WER & CER
# ============================================
def calculate_wer(reference: str, hypothesis: str, clean_text: bool = True) -> dict:
    """
    Hitung Word Error Rate (WER) & Character Error Rate (CER) menggunakan jiwer.

    Args:
        reference: Teks ground truth rujukan
        hypothesis: Teks hasil transkripsi Whisper
        clean_text: Jika True, bersihkan teks sebelum menghitung metrik

    Returns:
        dict: {"wer": float, "cer": float, "accuracy": float, "substitutions": int, ...}
    """
    from jiwer import wer, cer, process_words

    ref = reference.strip()
    hyp = hypothesis.strip()

    if not ref:
        return {
            "wer": 0.0,
            "cer": 0.0,
            "accuracy": 100.0,
            "substitutions": 0,
            "insertions": 0,
            "deletions": 0,
            "total_ref_words": 0,
            "total_hyp_words": 0,
        }

    ref_eval = ref.lower()
    hyp_eval = hyp.lower()

    if clean_text:
        try:
            whisper_dir = str(Path(__file__).parent.parent)
            if whisper_dir not in sys.path:
                sys.path.insert(0, whisper_dir)
            from text_cleaner import clean
            ref_eval = clean(ref_eval).lower()
            hyp_eval = clean(hyp_eval).lower()
        except Exception:
            pass

    word_error_rate = wer(ref_eval, hyp_eval)
    char_error_rate = cer(ref_eval, hyp_eval)
    output_words = process_words(ref_eval, hyp_eval)

    accuracy_pct = max(0.0, (1 - word_error_rate) * 100)

    return {
        "wer": round(word_error_rate, 4),
        "cer": round(char_error_rate, 4),
        "accuracy": round(accuracy_pct, 2),
        "substitutions": output_words.substitutions,
        "insertions": output_words.insertions,
        "deletions": output_words.deletions,
        "total_ref_words": len(ref_eval.split()),
        "total_hyp_words": len(hyp_eval.split()),
    }


# ============================================
# FUNGSI: Hitung ROUGE
# ============================================
def calculate_rouge(reference: str, hypothesis: str) -> dict:
    """
    Hitung ROUGE-1, ROUGE-2, ROUGE-L menggunakan rouge-score.
    Returns: {"rouge1": float, "rouge2": float, "rougeL": float}
    """
    from rouge_score import rouge_scorer

    scorer = rouge_scorer.RougeScorer(
        ["rouge1", "rouge2", "rougeL"], use_stemmer=True
    )

    scores = scorer.score(reference.strip(), hypothesis.strip())

    return {
        "rouge1": round(scores["rouge1"].fmeasure, 4),
        "rouge2": round(scores["rouge2"].fmeasure, 4),
        "rougeL": round(scores["rougeL"].fmeasure, 4),
    }


# ============================================
# FUNGSI: Generate Report
# ============================================
def generate_report(results: list, output_dir: str, mode: str) -> dict:
    """Generate evaluation report."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # Filter results yang berhasil
    valid_results = [r for r in results if "wer" in r and r["wer"].get("total_ref_words", 0) > 0]

    if not valid_results:
        return {"error": "Tidak ada hasil valid", "total_samples": 0}

    # Hitung rata-rata WER & CER
    avg_wer = sum(r["wer"]["wer"] for r in valid_results) / len(valid_results)
    avg_cer = sum(r["wer"].get("cer", r["wer"]["wer"]) for r in valid_results) / len(valid_results)
    avg_accuracy = sum(r["wer"]["accuracy"] for r in valid_results) / len(valid_results)

    # Hitung rata-rata ROUGE (jika ada)
    has_rouge = any(r.get("rouge", {}).get("rouge1", 0) > 0 for r in valid_results)
    if has_rouge:
        rouge_results = [r for r in valid_results if r.get("rouge", {}).get("rouge1", 0) > 0]
        avg_rouge1 = sum(r["rouge"]["rouge1"] for r in rouge_results) / len(rouge_results) if rouge_results else 0
        avg_rouge2 = sum(r["rouge"]["rouge2"] for r in rouge_results) / len(rouge_results) if rouge_results else 0
        avg_rougeL = sum(r["rouge"]["rougeL"] for r in rouge_results) / len(rouge_results) if rouge_results else 0
    else:
        avg_rouge1 = avg_rouge2 = avg_rougeL = 0

    report = {
        "evaluation_date": datetime.now().isoformat(),
        "mode": mode,
        "config": {
            "whisper_url": Config.WHISPER_URL,
            "whisper_model": "faster-whisper",
            "whisper_language": Config.WHISPER_LANGUAGE,
            "deepseek_model": Config.DEEPSEEK_MODEL if mode == "full" else "N/A",
        },
        "total_samples": len(results),
        "valid_samples": len(valid_results),
        "failed_samples": len(results) - len(valid_results),
        "averages": {
            "wer": round(avg_wer, 4),
            "cer": round(avg_cer, 4),
            "accuracy_pct": round(avg_accuracy, 2),
            "rouge1": round(avg_rouge1, 4) if has_rouge else None,
            "rouge2": round(avg_rouge2, 4) if has_rouge else None,
            "rougeL": round(avg_rougeL, 4) if has_rouge else None,
        },
        "details": results,
    }

    # Simpan ke file
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    report_file = output_path / f"evaluasi_{timestamp}.json"
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    logger.info(f"Report saved to: {report_file}")

    return report


# ============================================
# FUNGSI EKSPLISIT: Evaluasi STT (Whisper)
# ============================================
def evaluate_stt(
    samples_path: str = None,
    split: str = "test",
    limit: int = 100,
    audio_dir: str = None,
    whisper_url: str = None,
    output_dir: str = "results",
    seed: int = 42,
    clean_text: bool = True,
) -> dict:
    """
    Fungsi modular reusable untuk mengevaluasi akurasi Speech-To-Text Whisper.

    Args:
        samples_path: Path opsional ke file TSV ground truth
        split: Split dataset Common Voice ('test', 'dev', 'validated') (default: 'test')
        limit: Batas jumlah sample klip audio (default: 100 klip untuk evaluasi efisien)
        audio_dir: Directory khusus klip audio .mp3
        whisper_url: URL server Whisper (default: localhost:8001/transcribe)
        output_dir: Directory folder penyimpanan report JSON
        seed: Random seed untuk reproducible sampling (default: 42)
        clean_text: Apakah teks dibersihkan/dinormalisasi sebelum evaluasi (default: True)

    Returns:
        dict: Summary evaluasi STT beserta detail per sample.
    """
    load_env()
    if whisper_url:
        Config.WHISPER_URL = whisper_url

    print("=" * 60)
    print("   EVALUASI SPEECH-TO-TEXT (STT) - WHISPER")
    print("=" * 60)
    print(f"Whisper Server : {Config.WHISPER_URL}")
    print(f"Split Dataset  : {split}")
    print(f"Limit Clip     : {limit if limit else 'ALL'}")
    print(f"Random Seed    : {seed}")
    print()

    samples = load_ground_truth_tsv(
        tsv_path=samples_path,
        split=split,
        audio_dir=audio_dir,
        limit=limit,
        random_seed=seed,
    )

    print(f"Memproses evaluasi {len(samples)} klip audio...")
    print()

    results = []
    success_count = 0
    fail_count = 0

    for i, sample in enumerate(samples):
        sample_num = i + 1
        audio_path = sample["audio_path"]
        ref_transcript = sample["reference_transcript"]

        if sample_num % 10 == 0 or sample_num == 1:
            print(f"Processing clip {sample_num}/{len(samples)}: {os.path.basename(audio_path)}")

        try:
            stt_result = transcribe_audio(audio_path)
            hyp_transcript = stt_result["text"]
        except Exception as e:
            fail_count += 1
            logger.error(f"Transcription failed for clip {sample_num} ({os.path.basename(audio_path)}): {e}")
            results.append({
                "sample": sample_num,
                "audio": os.path.basename(audio_path),
                "error": str(e),
                "wer": {"wer": 1.0, "cer": 1.0, "accuracy": 0.0, "total_ref_words": len(ref_transcript.split())},
            })
            continue

        wer_result = calculate_wer(ref_transcript, hyp_transcript, clean_text=clean_text)
        success_count += 1

        results.append({
            "sample": sample_num,
            "audio": os.path.basename(audio_path),
            "transcription": {
                "reference": ref_transcript,
                "hypothesis": hyp_transcript,
            },
            "wer": wer_result,
        })

    report = generate_report(results, output_dir, mode="wer_only")

    print()
    print("=" * 60)
    print("   RINGKASAN HASIL EVALUASI STT")
    print("=" * 60)
    print(f"Total Samples  : {report.get('total_samples', 0)}")
    print(f"Valid Samples  : {report.get('valid_samples', 0)}")
    print(f"Failed Samples : {report.get('failed_samples', 0)}")
    print()
    if report.get("averages"):
        print(f"  Rata-rata WER (Word Error Rate) : {report['averages']['wer']}")
        if "cer" in report["averages"]:
            print(f"  Rata-rata CER (Char Error Rate) : {report['averages']['cer']}")
        print(f"  Rata-rata Akurasi Transkripsi    : {report['averages']['accuracy_pct']}%")
    print()
    print(f"Report tersimpan di folder '{output_dir}'")
    print("=" * 60)
    print()

    # Detail per sample (max 20)
    print("--- Detail Per Sample (max 20) ---")
    for r in results[:20]:
        if r["wer"].get("total_ref_words", 0) > 0:
            print(
                f"  Sample {r['sample']} ({r['audio']}): "
                f"WER={r['wer']['wer']} | CER={r['wer'].get('cer', '-')} | Akurasi={r['wer']['accuracy']}%"
            )
        else:
            print(f"  Sample {r['sample']} ({r['audio']}): FAILED - {r.get('error', 'unknown')}")

    return report


def run_evaluation_wer_only(samples_path: str, output_dir: str, limit: int = 100, audio_dir: str = None):
    """Wrapper backwards compatibility untuk evaluasi STT."""
    return evaluate_stt(
        samples_path=samples_path,
        limit=limit,
        audio_dir=audio_dir,
        output_dir=output_dir,
    )




# ============================================
# MAIN: Jalankan Evaluasi (Full - JSON)
# ============================================
def run_evaluation_full(samples_path: str, output_dir: str):
    """Pipeline evaluasi WER + ROUGE (untuk samples.json)."""
    print("=" * 60)
    print("   EVALUASI WER & ROUGE - Meeting Notulensi System")
    print("=" * 60)
    print()

    # Load config
    load_env()
    Config.DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", Config.DEEPSEEK_API_KEY)
    Config.DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", Config.DEEPSEEK_MODEL)

    # Load ground truth
    samples = load_ground_truth_json(samples_path)

    # Cek Whisper Server
    print(f"Whisper Server: {Config.WHISPER_URL}")
    print(f"DeepSeek Model: {Config.DEEPSEEK_MODEL}")
    print(f"Total Samples:  {len(samples)}")
    print()

    results = []

    for i, sample in enumerate(samples):
        sample_num = i + 1
        audio_path = sample["audio_path"]
        ref_transcript = sample["reference_transcript"]
        ref_summary = sample.get("reference_summary", "")

        print(f"--- Sample {sample_num}/{len(samples)} ---")
        print(f"Audio: {os.path.basename(audio_path)}")

        # Resolve relative path
        if not os.path.isabs(audio_path):
            audio_path = str(Path(samples_path).parent / audio_path)

        # 1. Transkripsi via Whisper
        print("  [1/4] Transkripsi via Whisper...")
        try:
            stt_result = transcribe_audio(audio_path)
            hyp_transcript = stt_result["text"]
            print(f"        Transkrip: {hyp_transcript[:100]}...")
        except Exception as e:
            print(f"        ERROR transkripsi: {e}")
            logger.error(f"Transcription failed for sample {sample_num}: {e}")
            results.append({
                "sample": sample_num,
                "audio": os.path.basename(sample["audio_path"]),
                "error": str(e),
                "wer": {"wer": 0, "accuracy": 0},
                "rouge": {"rouge1": 0, "rouge2": 0, "rougeL": 0},
            })
            continue

        # 2. Hitung WER
        print("  [2/4] Hitung WER...")
        wer_result = calculate_wer(ref_transcript, hyp_transcript)
        print(f"        WER: {wer_result['wer']} ({wer_result['accuracy']}% akurasi)")

        # 3. Summarize via DeepSeek (hanya jika ada reference summary)
        ai_summary = ""
        nlp_result = {"ringkasan": "", "model": "skipped"}
        rouge_result = {"rouge1": 0, "rouge2": 0, "rougeL": 0}

        if ref_summary:
            print("  [3/4] Summarize via DeepSeek...")
            try:
                nlp_result = summarize_text(hyp_transcript)
                ai_summary = nlp_result["ringkasan"]
                print(f"        Summary: {ai_summary[:100]}...")
            except Exception as e:
                print(f"        ERROR summarization: {e}")
                logger.error(f"Summarization failed for sample {sample_num}: {e}")

            # 4. Hitung ROUGE
            print("  [4/4] Hitung ROUGE...")
            if ai_summary:
                rouge_result = calculate_rouge(ref_summary, ai_summary)
            print(
                f"        ROUGE-1: {rouge_result['rouge1']} | "
                f"ROUGE-2: {rouge_result['rouge2']} | "
                f"ROUGE-L: {rouge_result['rougeL']}"
            )
        else:
            print("  [3/4] Skip summarization (no reference summary)")
            print("  [4/4] Skip ROUGE (no reference summary)")

        # Simpan hasil
        results.append({
            "sample": sample_num,
            "audio": os.path.basename(sample["audio_path"]),
            "transcription": {
                "reference": ref_transcript,
                "hypothesis": hyp_transcript,
            },
            "summarization": {
                "reference": ref_summary,
                "hypothesis": ai_summary,
                "structured": nlp_result.get("structured", {}),
            },
            "wer": wer_result,
            "rouge": rouge_result,
        })
        print()

    # Generate report
    print("=" * 60)
    print("   HASIL EVALUASI")
    print("=" * 60)
    print()

    if not results:
        print("Tidak ada hasil untuk di-raporkan.")
        return

    report = generate_report(results, output_dir, mode="full")

    # Print summary
    print(f"Total Samples: {report['total_samples']}")
    print()
    print("--- STT Accuracy (WER) ---")
    print(f"  Rata-rata WER:    {report['averages']['wer']}")
    print(f"  Rata-rata Akurasi: {report['averages']['accuracy_pct']}%")
    print()

    if report["averages"].get("rouge1") is not None:
        print("--- NLP Quality (ROUGE) ---")
        print(f"  Rata-rata ROUGE-1: {report['averages']['rouge1']}")
        print(f"  Rata-rata ROUGE-2: {report['averages']['rouge2']}")
        print(f"  Rata-rata ROUGE-L: {report['averages']['rougeL']}")
    else:
        print("--- NLP Quality (ROUGE) ---")
        print("  Tidak ada reference summary untuk perbandingan")

    print()
    print(f"Report tersimpan: results/evaluasi_*.json")
    print()

    # Print per-sample detail
    print("--- Detail Per Sample ---")
    for r in results:
        if r["wer"].get("total_ref_words", 0) > 0:
            print(
                f"  Sample {r['sample']}: "
                f"WER={r['wer']['wer']} ({r['wer']['accuracy']}%) | "
                f"R1={r['rouge']['rouge1']} R2={r['rouge']['rouge2']} RL={r['rouge']['rougeL']}"
            )
        else:
            print(f"  Sample {r['sample']}: FAILED - {r.get('error', 'unknown')}")


# ============================================
# ENTRY POINT
# ============================================
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Evaluasi WER, CER & ROUGE untuk Meeting Notulensi System & STT Whisper"
    )
    parser.add_argument(
        "--format",
        choices=["json", "tsv"],
        default="tsv",
        help="Format ground truth: json (samples.json) atau tsv (Common Voice TSV) (default: tsv)",
    )
    parser.add_argument(
        "--split",
        choices=["test", "dev", "validated"],
        default="test",
        help="Split dataset Common Voice untuk TSV: test, dev, atau validated (default: test)",
    )
    parser.add_argument(
        "--samples",
        default=None,
        help="Path opsional ke file ground truth TSV/JSON",
    )
    parser.add_argument(
        "--output",
        default="results",
        help="Directory untuk menyimpan hasil evaluasi (default: results/)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=100,
        help="Batasi jumlah sample clip untuk evaluasi efisien (default: 100, set 0 untuk semua klip)",
    )
    parser.add_argument(
        "--audio-dir",
        default=None,
        help="Directory berisi audio files (default: auto-detect di ground_truth/id/clips)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed untuk reproducible sampling (default: 42)",
    )
    args = parser.parse_args()

    random.seed(args.seed)
    limit_val = None if args.limit <= 0 else args.limit

    if args.format == "tsv":
        evaluate_stt(
            samples_path=args.samples,
            split=args.split,
            limit=limit_val,
            audio_dir=args.audio_dir,
            output_dir=args.output,
            seed=args.seed,
        )
    else:
        samples_file = args.samples or "ground_truth/samples.json"
        run_evaluation_full(samples_file, args.output)

