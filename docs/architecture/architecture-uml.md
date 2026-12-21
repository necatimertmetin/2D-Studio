# 2D Studio · Mimari

Mevcut uygulamanın kavramsal bileşenleri. Planlanan harici LLM ve üretim orkestrasyonu bu şemada mevcut özellik olarak gösterilmez.

```mermaid
flowchart TD
  UI[React Studio] --> API[Python HTTP API]
  Launcher[Kontrol merkezi] --> API
  Launcher --> Comfy[ComfyUI]
  API --> Assistant[2D asistanı]
  Assistant --> LLM[Yerel LLM]
  Assistant --> Queue[İş kuyruğu]
  API --> Queue
  Queue --> Engine[Üretim motoru]
  Engine --> Comfy
  Comfy --> Media[Yerel medya]
  API --> Media
  API --> LoRA[LoRA yönetimi]
```

| Bileşen | Kaynak |
|---|---|
| Arayüz | [frontend](../../frontend) |
| HTTP API | [server](../../backend/server) |
| Üretim | [generation](../../backend/generation) |
| Kuyruk | [jobs](../../backend/jobs) |
| Asistan | [twod](../../backend/twod) |
| Dil modeli | [llm](../../backend/llm) |
| Medya | [media](../../backend/media) |
| LoRA | [lora](../../backend/lora) |
| Süreç yönetimi | [studio_processes.py](../../backend/studio_processes.py) |

API belgeleri: http://localhost/api/v1/docs. Mevcut HTTP katmanında aiohttp ve Core2 çalışmaları bulunur; framework geçişinin tamamlandığı varsayılmamalıdır.

## Üretim akışı

```mermaid
sequenceDiagram
  participant U as Studio
  participant A as API
  participant Q as Kuyruk
  participant C as ComfyUI
  U->>A: Üretim isteği
  A->>Q: İş kaydı
  Q->>C: Workflow gönderimi
  C-->>Q: İlerleme ve çıktı
  Q-->>A: İş durumu
  A-->>U: Durum ve medya
```

Bu şema kavramsaldır; tüm hata, iptal ve yeniden başlatma yollarını kapsamaz. Güncel davranış için kaynak kod ve API belgeleri esas alınmalıdır.
