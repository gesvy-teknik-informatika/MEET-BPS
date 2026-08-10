#!/usr/bin/env python3
"""
Contoh Penggunaan Fungsi Evaluasi Speech-to-Text (STT) Whisper.
=============================================================
Skrip ini menunjukkan cara memanggil fungsi `evaluate_stt` dari Python.
"""

import sys
from pathlib import Path

# Tambahkan direktori evaluation ke sys.path
eval_dir = Path(__file__).parent
if str(eval_dir) not in sys.path:
    sys.path.insert(0, str(eval_dir))

from evaluate import evaluate_stt

if __name__ == "__main__":
    print("Menjalankan Evaluasi STT dengan 100 Clip Sampling...")

    # Jalankan evaluasi STT dengan sampling 100 clip dari dataset split 'test'
    results = evaluate_stt(
        split="test",       # Pilihan split: 'test', 'dev', 'validated'
        limit=100,          # Mengambil 100 klip saja agar evaluasi efisien & cepat
        seed=42,            # Random seed agar hasil konsisten
        output_dir="results"
    )
    
    print("\nHasil Evaluasi Selesai:")
    print(f"Rata-rata WER: {results['averages']['wer']}")
    print(f"Rata-rata CER: {results['averages']['cer']}")
    print(f"Rata-rata Akurasi: {results['averages']['accuracy_pct']}%")
