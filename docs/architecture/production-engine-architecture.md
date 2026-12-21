# 2D Production Engine — Mimari Taslak

Durum: Production Engine öneri aşamasında. Güncelleme: 2026-12-20.

Galeri Detay bölümünde mevcut kaynak/çıktı ilişkilerini gösteren soyağacı ve yeni düzenlemelerde kaynak kimliği kaydı bulunuyor. Bu ilişkiler Production Engine için kalıcı DAG, görev uzlaştırma veya idempotency sağlamıyor. Bunlar önerilen MVP kapsamında açık.

## Amaç
2D'nin çok aşamalı görsel, video, müzik, ses ve gelecekteki medya üretimlerini tek prodüksiyon olarak yönetmesi. ComfyUI model yürütücüsü olarak kalır; Production Engine mevcut görev kuyruğunun üzerinde çalışır.

## Katmanlar
1. 2D yönetmen: kullanıcı niyeti, yaratıcı plan, sahne ve kalite kararları.
2. Production Engine: DAG doğrulama, bağımlılıklar, kalıcı durum, onaylar, yeniden deneme ve iptal.
3. Mevcut kuyruk: GPU handoff, kaynak yönetimi, ETA ve iş yürütme.
4. Model adaptörleri: Krea, H3, ACE, LLM ve gelecekteki yetenekler.
5. Medya deposu: çıktı referansları, sürümler ve üretim geçmişi.

## DAG ve yürütme
Örnek: senaryo → sahne görselleri ve müzik → sahne videoları ve ses analizi → kalite kontrol ve ses düzenleme → final montaj. Bağımsız düğümler kaynak politikası izin verdiğinde ilerler; bağımlı düğümler gerekli çıktıları bekler. Döngüler reddedilir. LLM plan önerir; backend doğrular ve deterministik olarak yürütür.

## Önerilen sözleşmeler
- Production: id, plan_version, status, approval_policy, created_at.
- Node: id, capability, input_refs, dependencies, parameters, status, attempt, queue_job_id, output_refs.
- Artifact: id, media_type, storage_ref, producer_node_id, version, metadata.
- Adaptör: yetenek bildirimi, giriş/çıkış şeması, doğrulama, mevcut kuyruğa gönderim.

## İlkeler
- Model bağımsızlığı; model isimlerini orkestrasyon çekirdeğine gömme.
- Kalıcı durum ve restart sonrası reconciliation.
- Idempotency anahtarları ve atomik görev gönderimi; sohbet ve otonom yolun çift üretim oluşturmasını engelle.
- Seçici yeniden üretim; değişen çıktıların bağımlı düğümlerini geçersiz kıl, bağımsız çıktıları koru.
- Manuel veya otonom onay politikası; iptal ve retry sınırları.
- Sürümlendirilmiş planlar, çıktı kökeni ve alternatif sahneler.
- Aktif GPU işlerine müdahale etmeden mevcut kaynak yönetimini kullan.

## UI
Ayrı Sahne/Prodüksiyon sayfası: storyboard, sahne alternatifleri, referanslar, sesler, durum, onaylar. DAG backend ayrıntısıdır; node editörü zorunlu değildir. Tekil Oluştur ve Kuyruk akışları korunur.

## Uygulama öncesi
Mevcut otonom görev, draft, queue ve GPU handoff altyapısını incele; tekrar kullanılabilir parçaları belirle. İlk MVP: görsel → video bağımlılığı, kalıcı durum, restart recovery, idempotency ve seçici retry. Sonra dallanma, ses, montaj ve kalite kontrol. Ses anlama yetenekleri ve model uyumluluğu ayrıca doğrulanmalı. Anlamsal galeri kapsam dışı; medya türleri ve galeri tasarımı henüz değişiyor.
