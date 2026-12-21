# LoRA türleri: kişi, nesne, kavram, alan

Veri sayıları, rank ve adım değerleri deneysel başlangıç önerileridir; model, veri kalitesi ve eğitim ayarlarına göre değişir.

## Türler
| Tür | Örnek | Veri | Caption kuralı |
|---|---|---|---|
| Kişi | Karakter | 20-40, aynı kişi | Kimliği (yüz, saç, ten) YAZMA; kıyafet/poz/ortam yaz |
| Nesne | Alışveriş poşeti, otomobil | 20-40, farklı açı/ortam | Nesneyi tarif etme (tetik yeter); kişiyi, ortamı, rengi, açıyı YAZ |
| Kavram/kural | tam kapalı eşarp | 40-80, FARKLI kişiler | Kuralı tarif etme (saç hiç anılmaz); yüzü, kişiyi, kıyafeti, ortamı YAZ |
| Alan (domain) | "Krea Türkiye" | 500-3000 | Her şeyi doğal dille ve ayrıntılı yaz; istersen ortak tetik (`trkstyle`) |

- Nesnede iç ve dış ayrıysa (araba): ya iki tetik (`car exterior` / `car interior`) ya iki LoRA.
- Kavram LoRA'sında tek kişi olursa LoRA o yüzü de öğrenir; çeşitlilik şart.

## "Her şeye ayrı LoRA mı?" Hayır
- Alan LoRA'sı tek dosyadır; konuları caption'daki kelimeler ayırır.
- Büyük LoRA: rank 64-128, binlerce adım. Rank 32 / 1000 adım / 768 px gibi küçük bir eğitim profili yetersiz kalabilir.
- Tuzaklar: kavramlar sızar (her sahnede poşet), yazı ve logo bulanıklaşır, kesin kurallar sulanır.

## Doğru yapı: hibrit
1. Büyük alan LoRA'sı: ortam, sokak, ışık, genel his.
2. Küçük keskin LoRA'lar: sadece büyüğün başaramadığı şeyler (eşarp kuralı, belirli logo).
3. Birlikte kullanılır, güçleri ayarlanır.

## Eğitim kodu notu
- Eğitim hattının farklı türleri desteklemesi hedeflenir; model ve caption davranışı ayrıca doğrulanmalıdır. Kişiye özel olan tek parça `ACIKLAMA_SISTEM` (Qwen caption talimatı) ve `aciklama_duzelt` ("Photo of <tetik>.").
- Kod değişmeden: nesne/kavram için caption'lar sayfada elle yeniden yazılır.
- Kalıcı çözüm: sayfaya "tür" seçimi (kişi / nesne / kavram) ve türe göre caption talimatı.
