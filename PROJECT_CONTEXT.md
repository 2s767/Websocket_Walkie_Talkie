# Flutter Walkie-Talkie App — Loyiha Konteksti

> Bu hujjat loyihada nima qilinganini, qanday ishlashini va qanday holatda ekanini boshqa AI uchun to'liq tushuntiradi.

---

## 1. Loyiha Maqsadi

FastAPI WebSocket backend bilan ishlaydigan Flutter **walkie-talkie (PTT — Push To Talk)** mobil ilovasi yozildi.  
Foydalanuvchi bir xonaga ulanadi, tugmani bosib turadi → mikrofon yozadi → audio server orqali boshqa foydalanuvchilarga uzatiladi.

---

## 2. Backend Ma'lumotlari (Tayyor — O'zgartirilmagan)

Backend allaqachon tayyor edi. Flutter ilovasi shu backendga ulanadi.

```
WebSocket URL formatı: ws://<SERVER_IP>:8000/ws/{room_id}/{user_id}
```

### Protokol

| Yo'nalish | Format | Ma'no |
|---|---|---|
| Client → Server | `Binary (Uint8List)` | Audio chunk (PCM 16-bit, 16kHz, mono) |
| Client → Server | `JSON {"type": "start_talking"}` | PTT tugmasi bosildi |
| Client → Server | `JSON {"type": "stop_talking"}` | PTT tugmasi qo'yib yuborildi |
| Server → Client | `Binary` | Boshqa foydalanuvchining audio chunkı |
| Server → Client | `JSON {"type": "user_joined", "user_id": "..."}` | Kimdir xonaga kirdi |
| Server → Client | `JSON {"type": "user_left", "user_id": "..."}` | Kimdir xonadan chiqdi |
| Server → Client | `JSON {"type": "start_talking", "user_id": "..."}` | Kimdir gapirishni boshladi |
| Server → Client | `JSON {"type": "stop_talking", "user_id": "..."}` | Kimdir gapirishni to'xtatdi |

---

## 3. Loyiha Strukturasi

```
/home/airaports/StudioProjects/KotlinAndroidProjects/untitled/
├── pubspec.yaml                          ← dependencies qo'shilgan
├── android/app/src/main/AndroidManifest.xml  ← permissions qo'shilgan
├── ios/Runner/Info.plist                 ← mic permission qo'shilgan
└── lib/
    ├── main.dart                         ← App entry point
    ├── screens/
    │   └── home_screen.dart              ← Asosiy ekran (UI + logika)
    ├── services/
    │   ├── websocket_service.dart        ← WebSocket xizmati
    │   └── audio_service.dart            ← Audio yozish/ijro xizmati
    └── widgets/
        └── ptt_button.dart               ← PTT tugmasi widget
```

---

## 4. Har Bir Faylning Vazifasi

### `pubspec.yaml` — Dependencies

Qo'shilgan paketlar:
```yaml
dependencies:
  flutter_sound: ^9.2.13    # Audio yozish va ijro etish
  web_socket_channel: ^3.0.1 # WebSocket ulanish
  permission_handler: ^11.3.1 # Mikrofon ruxsati
```
> `flutter pub get` muvaffaqiyatli ishga tushirildi. Haqiqatda o'rnatilgan: `flutter_sound: 9.30.0`

---

### `lib/services/websocket_service.dart`

**Asosiy sinf:** `WebSocketService`  
**Muhim constant:** `const String serverUrl = 'ws://192.168.1.100:8000';` ← IP shu yerda o'zgartiriladi

**Enum:**
```dart
enum WsConnectionState { disconnected, connecting, connected }
```
> ⚠️ `ConnectionState` deb nomlash mumkin emas — Flutter framework'ining `ConnectionState` enum'i bilan **nom konflikti** bo'ladi. Shuning uchun `WsConnectionState` deb nomlandi.

**Asosiy metodlar:**
- `connect(roomId, userId)` — WebSocket ulanish, avval `connecting` state
- `disconnect()` — to'g'ri yopish (`normalClosure`)
- `sendAudioChunk(Uint8List)` — binary audio yuborish
- `sendStartTalking()` / `sendStopTalking()` — JSON control xabar
- `audioStream` → `Stream<Uint8List>` — kelgan audio chunks
- `jsonStream` → `Stream<Map<String, dynamic>>` — kelgan JSON xabarlar
- `connectionStateStream` → `Stream<WsConnectionState>` — holat o'zgarishlari

**Reconnect logikasi:**
- Max 5 marta urinish, har birida 3 soniya kutish
- `_shouldReconnect = false` bo'lsa qayta urinmaydi (foydalanuvchi o'zi uzgan)

---

### `lib/services/audio_service.dart`

**Asosiy sinf:** `AudioService`  
**Audio format:** PCM 16-bit, 16kHz, mono (backend bilan mos)

**Muhim konstantalar:**
```dart
const int kSampleRate = 16000;
const int kNumChannels = 1;
const int kChunkSize = 4096;   // Recording chunk hajmi
const int kBufferSize = 8192;  // Playback buffer hajmi
```

**Asosiy metodlar:**
- `initialize()` → bool — recorder + player ochish, mic ruxsat so'rash
- `startRecording()` — mikrofon yozishni boshlash
- `stopRecording()` — to'xtatish
- `playAudioChunk(Uint8List)` — kelgan audionu dinamikdan chiqarish
- `stopPlayback()` — ijroni to'xtatish
- `onAudioChunk` — callback: yozilgan har bir chunk shu orqali qaytariladi

**flutter_sound 9.30.0 API nozikliklari:**
```dart
// startPlayerFromStream uchun BARCHA parametrlar required:
await _player.startPlayerFromStream(
  codec: Codec.pcm16,
  numChannels: kNumChannels,
  sampleRate: kSampleRate,
  interleaved: true,   // TRUE bo'lishi SHART — feedUint8FromStream uchun
  bufferSize: kBufferSize,
);

// Audio uzatish uchun yangi API:
await _player.feedUint8FromStream(audioBytes);
// NOT: feedFromStream() — deprecated
// NOT: FoodData/FoodEvent — deprecated

// Recording stream:
await _recorder.startRecorder(
  toStream: streamController.sink,  // Uint8List stream
  codec: Codec.pcm16,
  ...
);
```

---

### `lib/widgets/ptt_button.dart`

**Asosiy sinf:** `PttButton` (StatefulWidget)

**Props:**
```dart
final VoidCallback onPressStart;  // LongPress boshlanganda
final VoidCallback onPressEnd;    // LongPress tugaganda
final bool isRecording;           // Holat
```

**Holatlari:**
- `isRecording = false` → Kulrang tugma, "BOSIB TURING" yozuvi, `Icons.mic_none_rounded`
- `isRecording = true` → Qizil tugma, "GAPIRYAPSIZ" yozuvi, `Icons.mic`, 3 qatlamli pulsing ripple animatsiya

**Animatsiya:** `AnimationController` (900ms, reverse repeat) → `ScaleTransition` + `Opacity` — 3 ta konsentrik doira kengayib/torayadi

---

### `lib/screens/home_screen.dart`

**Asosiy sinf:** `_HomeScreenState`

**State o'zgaruvchilari:**
```dart
WsConnectionState _connState;   // Ulanish holati
bool _isRecording;              // PTT holati
bool _audioInitialized;         // Mikrofon tayyor?
String _speakerStatus;          // Hozir kim gapirmoqda (user_id)
Set<String> _members;           // Xona a'zolari
```

**UI tarkibi (yuqoridan pastga):**
1. `AppBar` — "WalkieTalkie" + o'ng tomonda rangli holat dot (ULANGAN/ULANMOQDA/UZILGAN)
2. **Input card** — Room ID TextField + User ID TextField + "Ulaning"/"Uzilish" tugmasi
3. **PTT section** — ma'lumot matni + `PttButton` (ulanmagan bo'lsa `opacity: 0.35`)
4. **Speaker banner** — kim gapirmoqda (faqat `_speakerStatus` to'liq bo'lsa ko'rinadi) + `_WaveIndicator` animatsiyasi
5. **Members card** — xonadagi barcha foydalanuvchilar ro'yxati

**Oqim:**
```
Ulaning tugmasi → _wsService.connect()
  → connectionStateStream → connected
  → _subscribeStreams() chaqiriladi
    → audioStream → playAudioChunk()
    → jsonStream → members/speaker state yangilanadi

PTT pressed → _onPttStart()
  → setState(isRecording=true)
  → sendStartTalking() [JSON]
  → audioService.startRecording()
    → onAudioChunk callback → sendAudioChunk() [Binary]

PTT released → _onPttEnd()
  → stopRecording()
  → sendStopTalking() [JSON]
  → setState(isRecording=false)
```

---

### `lib/main.dart`

```dart
// Dark theme, portrait-only, system status bar transparent
runApp(WalkieTalkieApp()) → MaterialApp(home: HomeScreen())
```

---

## 5. Platform Konfiguratsiyasi

### Android (`AndroidManifest.xml`) ✅
```xml
<uses-permission android:name="android.permission.RECORD_AUDIO" />
<uses-permission android:name="android.permission.INTERNET" />
```

### iOS (`Info.plist`) ✅
```xml
<key>NSMicrophoneUsageDescription</key>
<string>This app needs microphone access for walkie-talkie functionality</string>
```

---

## 6. Dizayn Tizimi

| Element | Qiymat |
|---|---|
| Fon rangi | `#0D1B2A` (to'q ko'k-qora) |
| Karta rangi | `#1B2838` |
| Accent rang | `#00E5FF` (cyan) |
| Ulangan | `#00E676` (yashil) |
| Uzilgan | `#EF5350` (qizil) |
| Yozish rang | `#E53935` (to'q qizil) |
| Font | Roboto (Material default) |

---

## 7. Tekshiruv Natijalari

```
dart analyze lib/
→ No issues found!   ✅
```

```
flutter pub get
→ Got dependencies!  ✅
```

---

## 8. Kelajakdagi Ehtimoliy Vazifalar

Quyidagi narsalar hali qilinmagan (kerak bo'lsa qo'shish mumkin):

- [ ] Notification (background audio)
- [ ] Audio codec optimallashtirish (Opus — kichikroq bandwidth)
- [ ] Xona tarixi / loglash
- [ ] Bir nechta xona qo'llab-quvvatlash
- [ ] Volume/mute controls
- [ ] Speaker identification (kim gapirmoqda avatar bilan)
- [ ] Connection quality indicator
- [ ] Unit testlar

---

## 9. Server IP ni O'zgartirish

```dart
// lib/services/websocket_service.dart — 1-qator:
const String serverUrl = 'ws://192.168.1.100:8000';
//                              ^^^^^^^^^^^^^^^ ← shu yerga haqiqiy IP yozing
```

---

## 10. Loyiha Holati

**Tayyor va ishga tushishga:** ✅  
Faqat `serverUrl` dagi IP manzilni real server IP ga o'zgartirish kerak, so'ng qurilmada ishga tushirish mumkin.
