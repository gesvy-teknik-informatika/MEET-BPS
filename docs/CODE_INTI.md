# Code Inti — Backend Laravel

Dokumentasi ini menjelaskan alur penting dan code inti di sisi backend (Laravel 12).

---

## Daftar Isi

1. [AI Pipeline Meeting (Otomatis)](#1-ai-pipeline-meeting-otomatis)
2. [Audio Notulensi Mandiri (LiveAudio)](#2-audio-notulensi-mandiri-liveaudio)
3. [Alur Meeting (Create → Join → Room)](#3-alur-meeting-create--join--room)
4. [Services (Summarizer & Transcriber)](#4-services-summarizer--transcriber)
5. [Access Control System](#5-access-control-system)
6. [WebRTC & LiveKit — Video Conference](#6-webrtc--livekit--video-conference-implementation)
7. [Real-Time Events (WebRTCSignal)](#7-real-time-events-webrtcsignal)
8. [Enums Pipeline](#8-enums-pipeline)
9. [Model Relationships Map](#9-model-relationships-map)

---

## 1. AI Pipeline Meeting (Otomatis)

Dipicu ketika user mengupload rekaman di meeting room. File diupload → pipeline 4 tahap berjalan async via queue.

### Trigger

`app/Http/Controllers/MeetingController.php:223` — `uploadRecording()`:

1. Validasi file (max 2GB)
2. Simpan file ke `storage/app/meetings/{id}/raw-{uniqid}.{ext}`
3. Buat record `RekamanAudio` (tipe: audio/video)
4. **Jika audio** → panggil `MeetingAiPipelineDispatcher::startFromRekaman($rekaman)`

### Dispatcher

`app/Services/MeetingAiPipelineDispatcher.php`:

```php
Bus::chain([
    new ExtractAudioFromRecordingJob($rekamanId),
    new TranscribeRecordingJob($rekamanId),
    new SummarizeTranscriptToNotulensiJob($meetingId),
    new GenerateNotulensiPdfJob($meetingId),
])->catch(function (\Throwable $e) use ($meetingId) {
    Meeting::find($meetingId)?->markPipelineFailed('chain', $e->getMessage());
})->dispatch();
```

Pipeline status diupdate: `idle` → `processing` → `completed` / `failed`.

### Stage 1: ExtractAudioFromRecordingJob

`app/Jobs/Meeting/ExtractAudioFromRecordingJob.php`

- Memanggil `AudioExtractionService::extractToMp3()`
- Input: file rekaman mentah → Output: MP3
- Update `rekaman_audio.extracted_audio_path`
- Fallback: jika FFmpeg tidak tersedia, pakai file asli

### Stage 2: TranscribeRecordingJob

`app/Jobs/Meeting/TranscribeRecordingJob.php`

- Memanggil `OpenAITranscriptionService::transcribeFile()`
- Input: file audio → Output: teks transkrip
- Create/update `Transkrip` (model), simpan `hasil_transkrip`
- Merge usage tokens ke `meeting.openai_usage_total`

### Stage 3: SummarizeTranscriptToNotulensiJob

`app/Jobs/Meeting/SummarizeTranscriptToNotulensiJob.php`

- Ambil `Transkrip` dari meeting
- Panggil `NotulensiSummarizerService::summarize()` → panggil DeepSeek
- Create/update `Notulensi` dengan `structured_summary` (JSON) dan `ringkasan`

### Stage 4: GenerateNotulensiPdfJob

`app/Jobs/Meeting/GenerateNotulensiPdfJob.php`

- Generate PDF dari `Notulensi` via DomPDF (`pdf.notulensi`)
- Simpan path ke `notulensi.file_pdf`
- Create `Arsip` (arsip)
- Set `pipeline_status = completed`

### Pipeline Status Enum

`app/Enums/MeetingPipelineStatus.php`:
- `idle`, `awaiting_recording`, `recording`, `processing`, `completed`, `failed`

### Pipeline Stage Enum

`app/Enums/MeetingPipelineStage.php`:
- `extract_audio`, `transcribe`, `summarize`, `generate_pdf`

---

## 2. Audio Notulensi Mandiri (LiveAudio)

Fitur merekäm audio di luar meeting, transkrip via Whisper lokal, ringkasan via AI.

### Flow Baru (Frontend-driven, async)

`app/Http/Controllers/AudioController.php`:

```
Step 1: saveRaw()
   ├─ Upload audio → store di storage/public/live_audios/
   ├─ Create LiveAudio (user_id, file_path, mime_type, ...)
   └─ Create RekamanAudio (biar muncul di admin)

Step 2: transcribe()
   ├─ Dispatch WhisperTranscribeJob($liveAudioId)
   └─ Return status "processing"

Step 3: Frontend polling transcribeStatus(id)
   └─ Cek liveAudio.transcript → return "completed" jika sudah ada

Step 4: save()
   └─ Simpan notulensi_teks (JSON dari frontend) + transcript
```

### Flow Lama (Queue)

`upload()` → dispatch `ProcessLiveAudioJob`:

1. Transcribe via `OpenAITranscriptionService`
2. Summarize via `NotulensiSummarizerService`
3. Simpan `transcript` + `notulensi_teks` (JSON) ke LiveAudio

### Jobs LiveAudio

| Job | Fungsi | Service |
|-----|--------|---------|
| `WhisperTranscribeJob` | Transkripsi via Whisper.cpp lokal | `WhisperCppService` |
| `ProcessLiveAudioJob` | Transkrip + Summarize (legacy) | `OpenAITranscriptionService` + `NotulensiSummarizerService` |

---

## 3. Alur Meeting (Create → Join → Room)

### Create Meeting

`MeetingController@store()`:

1. Validasi input (nama, tipe: instant/scheduled, akses: semua_orang/pilih_user)
2. Create `Meeting` dengan default status `Menunggu` (scheduled) / `Berlangsung` (instant)
3. Jika `akses_meeting = pilih_user` → sync `accessUsers` (pivot `meeting_access_users`)
4. Jika instant + online → redirect ke room

### Join Meeting

`MeetingController@join()`:

1. Validasi `meeting_id`
2. Cek akses jika invitation-only (`isInvitationOnly()`)
3. Panggil `enterMeeting()`:
   - Cek apakah user sudah join (left_at null) → return true
   - Cek limit active participants (MAX = 999)
   - `updateOrCreate` participant dengan `joined_at = now()`
4. Redirect ke room

### Room Page

`MeetingController@room($id)`:

1. `enterMeeting()` (join jika belum)
2. Jika status `Menunggu` → update jadi `Berlangsung`
3. Load LiveKit URL dari config
4. Render `meeting.room` dengan `$meeting`, `$liveKitUrl`, `$isCreator`, `$isAdmin`

### Leave & End

| Method | Fungsi |
|--------|--------|
| `leave()` | Set `left_at = now()` untuk participant |
| `end()` | Set `status_rapat = Selesai` + leave, hanya creator/admin |

### LiveKit Token

`getLiveKitToken()` — Generate JWT manual (tanpa library) untuk koneksi LiveKit:

- Header + Payload (iss, sub, exp, video permissions) + Signature HMAC-SHA256
- Room permissions: roomJoin, roomCreate, roomRecord, canPublish, canSubscribe

### Broadcast Signal

`broadcastSignal()` → Broadcast event WebRTC ke peserta lain via Reverb:

- Tipe: camera-toggle, screen-share-start/stop, recording-start/stop
- `broadcast(new WebRTCSignal(...))->toOthers()`

### Live Transcription

`saveLiveTranscript()`:

1. Append teks ke `Transkrip.hasil_transkrip`
2. Broadcast `WebRTCSignal` (type: transcription) ke peserta lain

### Generate Notulensi Live (On-Demand)

`generateLiveNotulensi()`:

1. Ambil transkrip dari meeting
2. Panggil `NotulensiSummarizerService::summarize()`
3. Create/update `Notulensi`
4. Generate PDF via DomPDF (sync)
5. Create `Arsip`
6. Set pipeline = completed

---

## 4. Services (Summarizer & Transcriber)

### NotulensiSummarizerService (Facade)

`app/Services/NotulensiSummarizerService.php`

Proxy yang saat ini cuma pake DeepSeek:

```php
public function summarize(string $transcript, ?string $meetingName = null): array
{
    $context = $meetingName ? "Rapat: {$meetingName}\n\n" : '';
    return $this->deepseek->summarize($context . $transcript);
}
```

### DeepSeekNotulensiSummarizerService

`app/Services/DeepSeekNotulensiSummarizerService.php`

- HTTP POST ke `{deepseek.base_url}/chat/completions`
- System prompt: jadi sekretaris → output JSON: `ringkasan`, `topik_dibahas`, `keputusan`, `action_items`, `risiko_catatan`
- Return: `[structured, ringkasan, model, usage]`

### GeminiNotulensiSummarizerService (Alternatif)

`app/Services/GeminiNotulensiSummarizerService.php`

- GET ke `https://api.siputzx.my.id/api/ai/gemini`
- Prompt mirip, output JSON sama
- Return: `[structured, ringkasan, model='Gemini (public API)', usage=[]]`

### OpenAINotulensiSummarizerService (Alternatif)

`app/Services/OpenAINotulensiSummarizerService.php`

- HTTP POST ke `{openai.base_url}/chat/completions`
- Pakai `response_format: json_object`
- Prompt lebih sederhana
- Return: `[structured, ringkasan, model, usage]`

### OpenAITranscriptionService

`app/Services/OpenAITranscriptionService.php`

- HTTP POST multipart ke `{openai.base_url}/audio/transcriptions`
- Model dari config, response_format: `verbose_json`
- Return: `[text, model, usage]`

### WhisperCppService

`app/Services/WhisperCppService.php`

- HTTP POST multipart ke `{services.whisper.url}`
- Untuk Whisper.cpp server lokal (port 8001)
- Return: teks transkrip

### AudioExtractionService

`app/Services/AudioExtractionService.php`

- Panggil FFmpeg: `ffmpeg -y -i {input} -vn -acodec libmp3lame -q:a 4 {output}`
- Binary: `ffmpeg/bin/ffmpeg.exe`
- Timeout: 3600s
- Return: bool sukses

---

## 5. Access Control System

### Spatie Permissions

Package: `spatie/laravel-permission`

**Roles**: `super_admin`, `admin`, `user`

**Middleware custom**: `user.permission:{permission}` — dipasang di route groups.

### Permission per Route (web.php)

| Permission | Route |
|------------|-------|
| `JoinMeeting` | `/join` |
| `ViewMeetingRoom` | `/meeting/{id}` |
| `CreateMeeting` | `/meeting/create` |
| `ManageMeetingRecording` | `/meeting/{meeting}/recording` |
| `UseMeetingBroadcast` | `/meeting/{meeting}/broadcast` |
| `AccessUserAgenda` | `/agenda` |
| `AccessUserNotulensi` | `/notulensi/*` |
| `DownloadUserNotulensi` | `/notulensi/*/pdf` |
| `UseLiveTranscription` | `/meeting/{meeting}/save-live-transcript` |
| `CreateUserAudio` | `/summarize` |

### Admin Permissions

Prefix `Admin*`:

| Permission | Fungsi |
|------------|--------|
| `AdminAccessDashboard` | Dashboard admin |
| `AdminAccessUsers` | CRUD users |
| `AdminAccessRoles` | CRUD roles (super_admin protected) |
| `AdminAccessMeetings` | CRUD meetings + notulensis |
| `AdminAccessAgendas` | Manage agendas |
| `AdminAccessArsips` | Manage transkrip + arsip |
| `AdminAccessRekamanAudio` | Manage rekaman audio/video |

### Content Access Levels

Tiga model punya sistem akses bertingkat:

**Meeting** (`akses_meeting`):
- `semua_orang` — semua user bisa join
- `pilih_user` — hanya user di pivot `meeting_access_users`

**Notulensi** (`akses_notulensi`):
- `participants` — hanya peserta meeting
- `all_users` — semua user
- `pilih_user` — user di pivot `notulensi_access_users`

**RekamanAudio** (`akses_rekaman`):
- `pemilik` — hanya pemilik
- `all_users` / `pilih_user` — via pivot `rekaman_audio_access_users`

### Gate/Policy Checks

- `assertActiveParticipant()` — cek user adalah peserta aktif (left_at null)
- `assertMayAccessMeetingDocuments()` — cek creator / Gate `view` / pernah join / akses notulensi
- `isInvitationOnly()` — `$this->akses_meeting === 'pilih_user'`
- `canUserAccess($userId)` — cek di pivot `accessUsers`

---

## 6. WebRTC & LiveKit — Video Conference Implementation

### 6.1 Apa Itu WebRTC?

**WebRTC** (Web Real-Time Communication) adalah standar browser untuk komunikasi audio, video, dan data secara _peer-to-peer_ tanpa perlu plugin. Komponen utamanya:

| Komponen | Fungsi |
|----------|--------|
| `getUserMedia()` | Akses kamera & mikrofon |
| `RTCPeerConnection` | Koneksi P2P untuk kirim media |
| `RTCDataChannel` | Kanal data P2P (opsional) |
| `getDisplayMedia()` | Screen sharing |

### 6.2 Arsitektur: LiveKit (SFU) + Echo/Reverb (Signaling)

Sistem ini menggunakan **LiveKit** sebagai SFU (_Selective Forwarding Unit_) — arsitektur _client-server_ bukan _peer-to-peer_ murni. Setiap client kirim media ke server, server forward ke client lain. Jauh lebih stabil dibanding P2P mesh.

```
┌─────────────────────────────────────────────────────────┐
│                    Browser                               │
│  ┌──────────────────┐      ┌──────────────────────────┐ │
│  │  LiveKit Client   │      │  Echo / Reverb Client    │ │
│  │  (livekit-client) │      │  (laravel-echo)          │ │
│  ├──────────────────┤      ├──────────────────────────┤ │
│  │  Media Tracks     │      │  Signaling Events        │ │
│  │  - Camera         │      │  - camera-toggle         │ │
│  │  - Microphone     │      │  - screen-share-*        │ │
│  │  - Screen Share   │      │  - recording-*           │ │
│  └────────┬─────────┘      │  - transcription          │ │
│           │                 └────────────┬─────────────┘ │
└───────────┼─────────────────────────────┼───────────────┘
            │                             │
            │ WebRTC (UDP)                │ WebSocket (TCP)
            ▼                             ▼
    ┌──────────────┐             ┌──────────────┐
    │  LiveKit      │             │  Laravel      │
    │  Server       │             │  Reverb       │
    │  :7880 (WS)   │             │  :8080        │
    │  :7881 (TCP)  │             │  (WebSocket)  │
    │  :7882 (UDP)  │             └──────────────┘
    └──────────────┘
```

**Dua koneksi terpisah:**
- **LiveKit** — handle media (video/audio/screen share) via WebRTC/UDP
- **Echo/Reverb** — handle signaling non-media via WebSocket/TCP

### 6.3 LiveKit Server

`docker/livekit.yaml`:

```yaml
port: 7880
keys:
  devkey: secret
rtc:
  tcp_port: 7881
  udp_port: 7882
```

Config di `config/livekit.php`:
```php
'server_url' => env('LIVEKIT_SERVER_URL', 'ws://localhost:7880'),
'api_key'   => env('LIVEKIT_API_KEY'),
'api_secret' => env('LIVEKIT_API_SECRET'),
```

### 6.4 Alur Koneksi dari Client

Dimulai dari `resources/views/meeting/room/scripts/livekit.blade.php` → `connectToLiveKit()`:

```
1. POST /meeting/{id}/livekit-token
   → Backend generate JWT token (MeetingController@getLiveKitToken)
   → Return { token, serverUrl }

2. new LiveKit.Room({
     adaptiveStream: true,   // turunkan resolusi video jauh
     dynacast: true,         // kirim resolusi sesuai kebutuhan
     videoCaptureDefaults: { resolution: LiveKit.VideoPresets.h720 }
   })

3. room.connect(serverUrl, token)   ← koneksi WebRTC ke LiveKit

4. Navigasi media:
   navigator.mediaDevices.getUserMedia({
     video: true,
     audio: { echoCancellation: true, noiseSuppression: true }
   })

5. Publish tracks ke room:
   - room.localParticipant.publishTrack(videoTrack, { source: 'camera' })
   - room.localParticipant.publishTrack(audioTrack, { source: 'microphone' })

6. subscribeEchoChannel()   ← koneksi signaling via Echo/Reverb
```

### 6.5 LiveKit Events (Client-side)

| Event di `resources/views/meeting/room/scripts/livekit.blade.php` | Penanganan |
|---------|------------|
| `RoomEvent.TrackSubscribed` | Render video card / screen share / start transcriber |
| `RoomEvent.TrackUnsubscribed` | Hapus video card / screen share |
| `RoomEvent.ParticipantDisconnected` | Hapus card + cleanup |
| `RoomEvent.ActiveSpeakersChanged` | Update speaking ring hijau |
| `RoomEvent.ConnectionStateChanged` | Update status koneksi UI |

### 6.6 LiveKit Token (Backend)

`MeetingController@getLiveKitToken()` — Generate JWT manual:

```php
// Header: { typ: 'JWT', alg: 'HS256' }
// Payload:
{
  iss: $apiKey,           // penerbit token
  sub: (string) $userId,  // subject
  exp: $now + 3600,       // expire 1 jam
  video: {
    room: (string) $meeting->id,
    roomJoin: true,
    roomCreate: true,
    roomRecord: true,
    canPublish: true,
    canSubscribe: true,
  },
  name: $user->name,
  identity: (string) $user->id,
  metadata: '{"user_id":...,"name":"..."}'
}
// Signature: HMAC-SHA256(header.payload, api_secret)
```

### 6.7 Signaling via Echo/Reverb (Non-Media Events)

Media (audio/video) jalan lewat LiveKit. Tapi event non-media lewat **Echo** (Laravel Reverb) via `WebRTCSignal` event:

| Event Signaling | Tujuan |
|----------------|--------|
| `camera-toggle` | Beri tahu peserta lain kamera mati → tampilkan avatar |
| `screen-share-start/stop` | Sinkronisasi screen share (takeover, stop) |
| `screen-share-takeover` | Ganti screen share dari peserta lain |
| `start-recording-broadcast` | Aktifkan transkripsi + indikator AI |
| `stop-recording-broadcast` | Matikan transkripsi |
| `screen-recording-start/stop` | Sinkronisasi rekaman layar |
| `transcription` | Relay teks transkrip ke peserta lain |

Client subscribe channel via `subscribeEchoChannel()` (`echo.blade.php`):

```js
const channel = window.Echo.private('meeting.' + meetingId);
channel.listen('.WebRTCSignal', async (e) => {
    const data = e.data ?? {};
    switch (data.type) { ... }
});
```

### 6.8 Layout Management

4 mode layout (di `layout.blade.php`):

| Mode | Deskripsi |
|------|-----------|
| **grid** | Grid 2x2/3x3 dengan pagination (6 per page) |
| **speaker** | Pembicara aktif besar + strip kecil di bawah |
| **sidebar** | Pembicara aktif besar + strip vertikal di samping |
| **spotlight** | Satu peserta fullscreen, overlay nama |

- Pinned participants selalu muncul di page 1
- `scheduleParticipantUIUpdate()` → debounce via `requestAnimationFrame`
- Layout preference disimpan di `localStorage` per meeting

### 6.9 Live Transcription (Whisper WebSocket)

Di `transcription.blade.php` — real-time speech-to-text tanpa backend:

```
Microphone track (dari LiveKit)
  → Buat AudioContext (16kHz sample rate)
  → ScriptProcessor node (4096 samples)
  → Voice Activity Detection (VAD): threshold 0.0002, hangover 10 frame
  → Saat bicara: akumulasi PCM buffer
  → Kirim Int16 PCM via WebSocket ke /ws/transcribe (Whisper server)
  → Terima JSON { text: "..." }
  → Tampilkan di sidebar transkrip
  → POST /meeting/{id}/save-live-transcript (simpan ke DB & broadcast)
```

### 6.10 Screen Recording (Canvas Capture)

Di `recording.blade.php` — rekam layar via canvas (bukan LiveKit built-in):

```
1. Canvas offscreen 1920x1080
2. Render composite: grid participant videos + screen share + nama
3. captureStream(15fps) → MediaRecorder (video/webm; codecs=vp8,opus)
4. Rekam 1 detik per chunk
5. Stop → gabung blob → POST /meeting/{id}/upload-screen-recording
```

### 6.11 Keamanan Channel

`routes/channels.php` — auth untuk private channel `meeting.{meetingId}`:

1. Jika user adalah **active participant** (left_at null) → grant
2. Jika user **pernah join** sebelumnya → grant
3. Jika active participant < 5 → auto-create participant → grant
4. Selainnya → deny

---

## 7. Real-Time Events (WebRTCSignal)

`app/Events/WebRTCSignal.php`

```php
class WebRTCSignal implements ShouldBroadcastNow
{
    public $meetingId;
    public $data;

    public function broadcastOn()
    {
        return new PrivateChannel('meeting.'.$this->meetingId);
    }

    public function broadcastAs()
    {
        return 'WebRTCSignal';
    }
}
```

### Channel Authorization

`routes/channels.php`:

```php
Broadcast::channel('meeting.{meetingId}', function ($user, $meetingId) {
    $meeting = Meeting::find($meetingId);
    if (!$meeting) return false;

    $participant = $meeting->participants()->where('user_id', $user->id)->first();

    if ($participant && $participant->left_at === null) return true;
    if ($participant) return true; // pernah join
    if ($meeting->activeParticipants()->count() < 5) {
        // Auto-add participant
        MeetingParticipant::create([...]);
        return true;
    }
    return false;
});
```

### Broadcast Events

Data dikirim via `broadcastSignal()`:

| Tipe | Payload |
|------|---------|
| `camera-toggle` | `{isOff: bool}` |
| `screen-share-start` | `{name: string}` |
| `screen-share-stop` | — |
| `screen-share-takeover` | `{name: string}` |
| `start-recording-broadcast` | — |
| `stop-recording-broadcast` | — |
| `transcription` (via saveLiveTranscript) | `{text, sender_id, sender_name}` |

---

## 8. Enums Pipeline

### MeetingPipelineStatus

`app/Enums/MeetingPipelineStatus.php`

| Case | Value | Arti |
|------|-------|------|
| `Idle` | `idle` | Belum ada aktivitas |
| `AwaitingRecording` | `awaiting_recording` | Menunggu rekaman |
| `Recording` | `recording` | Sedang merekam |
| `Processing` | `processing` | Pipeline AI berjalan |
| `Completed` | `completed` | Selesai (PDF siap) |
| `Failed` | `failed` | Gagal (ada error) |

### MeetingPipelineStage

`app/Enums/MeetingPipelineStage.php`

| Case | Value | Urutan |
|------|-------|--------|
| `ExtractAudio` | `extract_audio` | 1 |
| `Transcribe` | `transcribe` | 2 |
| `Summarize` | `summarize` | 3 |
| `GeneratePdf` | `generate_pdf` | 4 |

---

## 9. Model Relationships Map

```
User
  ├── hostedMeetings()    → Meeting (dibuat_oleh)
  ├── meetingParticipants → MeetingParticipant
  └── jabatan()           → Jabatan

Meeting
  ├── creator()           → User (dibuat_oleh)
  ├── agendas()           → Agenda
  ├── rekamanAudio()      → RekamanAudio
  ├── transkrip()         → Transkrip
  ├── notulensi()         → Notulensi
  ├── arsip()             → Arsip
  ├── participants()      → MeetingParticipant
  ├── activeParticipants()→ MeetingParticipant (left_at null)
  └── accessUsers()       → User (pivot meeting_access_users)

RekamanAudio
  ├── meeting()           → Meeting
  ├── user()              → User
  └── accessUsers()       → User (pivot rekaman_audio_access_users)

Transkrip → meeting()     → Meeting

Notulensi
  ├── meeting()           → Meeting
  ├── liveAudio()         → LiveAudio
  ├── arsip()             → Arsip
  └── accessUsers()       → User (pivot notulensi_access_users)

LiveAudio
  ├── user()              → User
  └── notulensi()         → Notulensi

Arsip
  ├── meeting()           → Meeting
  └── notulensi()         → Notulensi
```
