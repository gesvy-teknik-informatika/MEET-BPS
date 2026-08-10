# Evaluasi Sistem Meeting Notulensi - Whisper STT

## Informasi Umum

| Item | Nilai |
|------|-------|
| **Tanggal Evaluasi** | 10 Agustus 2026, 07:50 - 07:56 WIB |
| **Server** | 103.189.234.229 (idcloudhost VPS) |
| **Lokasi Script** | `/var/www/bps/whisper_server/evaluation/` |
| **Report JSON** | `results/evaluasi_20260810_075653.json` |

---

## Konfigurasi Sistem

### Whisper Server
| Item | Nilai |
|------|-------|
| **Library** | faster-whisper |
| **Model** | `small` |
| **Device** | CPU |
| **Bahasa** | Indonesia (`id`) |
| **Endpoint** | `http://127.0.0.1:8001/transcribe` |
| **Mode** | Raw PCM 16kHz |

### Dataset Evaluasi
| Item | Nilai |
|------|-------|
| **Sumber** | Common Voice Indonesian (Mozilla) |
| **Split** | `test` |
| **Total Klip** | 100 samples (random sampling, seed=42) |
| **Format Audio** | MP3 |
| **Ground Truth** | Teks transkripsi manual dari Common Voice |

---

## Cara Kerja Evaluasi

### Pipeline

```
┌─────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  Audio MP3  │ ──► │  Whisper Server  │ ──► │  Teks Output    │
│  (ground    │     │  (faster-whisper │     │  (hypothesis)   │
│   truth)    │     │   model small)   │     │                 │
└─────────────┘     └──────────────────┘     └────────┬────────┘
                                                       │
                                                       ▼
                                              ┌─────────────────┐
                                              │  Perbandingan   │
                                              │  dengan Ground  │
                                              │  Truth (referensi)│
                                              └────────┬────────┘
                                                       │
                                                       ▼
                                              ┌─────────────────┐
                                              │  Hitung Metrik: │
                                              │  - WER          │
                                              │  - CER          │
                                              │  - Akurasi (%)  │
                                              └─────────────────┘
```

### Penjelasan Metrik

| Metrik | Definisi | Rumus | Interpretasi |
|--------|----------|-------|-------------|
| **WER** (Word Error Rate) | Jumlah kesalahan kata dibagi total kata referensi | `(S + I + D) / N` | Makin kecil = makin akurat |
| **CER** (Character Error Rate) | Jumlah kesalahan karakter dibagi total karakter referensi | `(S + I + D) / N` | Sama, tapi di level karakter |
| **Akurasi** | Persentase transkripsi yang benar | `(1 - WER) × 100%` | Makin tinggi = makin akurat |

Keterangan:
- **S** = Substitusi (kata diganti)
- **I** = Insertion (kata ditambah)
- **D** = Deletion (kata dihapus)
- **N** = Total kata dalam referensi

---

## Hasil Evaluasi

### Ringkasan Utama

| Metrik | Nilai |
|--------|-------|
| **Total Samples** | 100 |
| **Valid Samples** | 100 |
| **Failed Samples** | 0 |
| **Rata-rata WER** | **0.2733** (27.33%) |
| **Rata-rata CER** | **0.1086** (10.86%) |
| **Rata-rata Akurasi** | **72.67%** |
| **Waktu Evaluasi** | ~6 menit |

### Distribusi Akurasi

| Range Akurasi | Jumlah Sample | Persentase |
|---------------|---------------|------------|
| **100%** | 33 | 33% |
| **80 - 99%** | 19 | 19% |
| **60 - 79%** | 23 | 23% |
| **40 - 59%** | 11 | 11% |
| **20 - 39%** | 9 | 9% |
| **0 - 19%** | 0 | 0% |
| **0%** | 5 | 5% |

```
Distribusi Akurasi Transkripsi:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
100%     ████████████████████████████████████  33
80-99%   ███████████████████                   19
60-79%   ████████████████████████              23
40-59%   ███████████                           11
20-39%   █████████                              9
0%       █████                                  5
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

---

## Analisis Detail

### Contoh Transkripsi Sempurna (Akurasi 100%)

| # | Audio | Referensi | Hasil Whisper |
|---|-------|-----------|---------------|
| 1 | `common_voice_id_20954345.mp3` | Tidak, tidak sakit. | Tidak, tidak sakit. |
| 2 | `common_voice_id_20954829.mp3` | Simpan itu dalam ingatanmu bahwa tidak ada jalan yang menyenangkan untuk semua. | Simpan itu dalam ingatanmu bahwa tidak ada jalan yang menyenangkan untuk semua. |
| 3 | `common_voice_id_20953941.mp3` | Terkadang dia bertingkah seolah-olah dia adalah bosku. | Terkadang dia bertingkah seolah-olah dia adalah bosku. |
| 4 | `common_voice_id_25295795.mp3` | Saya seminggu sekali pergi ke karaoke. | Saya seminggu sekali pergi ke karaoke. |
| 5 | `common_voice_id_19197584.mp3` | Berapa lama waktu yang dibutuhkan? | Berapa lama waktu yang dibutuhkan? |

### Contoh Transkripsi Gagal (Akurasi 0%)

| # | Audio | Referensi | Hasil Whisper | Masalah |
|---|-------|-----------|---------------|---------|
| 1 | `common_voice_id_20954191.mp3` | Tom menuang brandy ke dalam gelas. | *(kosong)* | Transkripsi kosong - audio tidak terdeteksi |
| 2 | `common_voice_id_22412708.mp3` | Awasi pria itu. | *(kosong)* | Transkripsi kosong - audio tidak terdeteksi |
| 3 | `common_voice_id_19487566.mp3` | Saya menyetujui usulnya. | Saya menilai tujuh ilusulnya. | Salah dengar kata "menyetujui" dan "usulnya" |
| 4 | `common_voice_id_24510307.mp3` | Mary belum mulai. | Merry Belom Mulai | Salah eja nama + informal |
| 5 | `common_voice_id_24018365.mp3` | Saya marah. | Sayang Mara | Salah dengar parah |

### Pola Kesalahan yang Ditemukan

| Jenis Kesalahan | Contoh | Frekuensi |
|-----------------|--------|-----------|
| **Transkripsi kosong** | Audio tidak terdeteksi sama sekali | 2 sample |
| **Salah dengar nama** | Mary → Meri/Merry | Umum |
| **Kata serupa fonetik** | muda → mudah, menyetujui → menilai tujuh | Umum |
| **Tanda baca berbeda** | koma vs titik | Sering |
| **Kapitalisasi berbeda** | tidak → Tidak | Sering |

---

## Kesimpulan

### Kekuatan
- **33% sample mencapai akurasi 100%** — Whisper sangat akurat untuk kalimat jelas
- **19% sample akurasi 80-99%** — hampir sempurna, hanya 1-2 kata salah
- **52% sample akurasi di atas 60%** — mayoritas transkripsi dapat dipahami
- **0% failed** — semua 100 sample berhasil diproses (tidak ada error)

### Kelemahan
- **5 sample akurasi 0%** — termasuk 2 transkripsi kosong
- **WER 27.33%** — rata-rata ada 27 kata per 100 kata yang salah
- **CER 10.86%** — kesalahan karakter lebih rendah dari kesalahan kata
- **Model `small` + CPU** — batasan performa dibanding model larger

### Saran Perbaikan

| Prioritas | Saran | Estimasi Peningkatan |
|-----------|-------|---------------------|
| **Tinggi** | Upgrade model ke `medium` atau `large-v3` | +5-10% akurasi |
| **Tinggi** | Tambahkan text normalization (lowercase, hapus tanda baca) sebelum evaluasi | +2-5% akurasi |
| **Sedang** | Gunakan GPU untuk model lebih besar | Faster inference |
| **Sedang** | Tambahkan language model post-processing | +3-7% akurasi |
| **Rendang** | Fine-tune model dengan dataset Indonesia khusus | +10-15% akurasi |

---

## Referensi

- **Common Voice Dataset**: https://commonvoice.mozilla.org/id
- **Faster Whisper**: https://github.com/SYSTRAN/faster-whisper
- **WER/CER Metrics**: https://en.wikipedia.org/wiki/Word_error_rate
- **Script Evaluasi**: `whisper_server/evaluation/evaluate.py`
- **Server Config**: `server.md`
