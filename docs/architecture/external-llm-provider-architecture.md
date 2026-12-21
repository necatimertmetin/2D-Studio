# 2D — Harici LLM Sağlayıcıları

Durum: Mimari öneri; uygulanmadı. Tarih: 2026-12-19.

## Amaç
2D kimliğini modelden ayırmak; kullanıcıya mevcut yerel LLM yanında isteğe bağlı OpenAI, Gemini, Anthropic, OpenRouter ve OpenAI uyumlu özel endpoint kullanımı sunmak. Yerel kullanım varsayılan olarak korunur. Harici sağlayıcılar özellikle GPU üretim sırasında meşgulken sohbet ve planlamanın devam etmesini sağlar.

## Mimari
`2D Chat → Context Builder → Provider Router → Provider Adapter → Ortak Tool Executor`

- Context Builder: mevcut kişilik, kimlik, sistem kuralları, hafıza, sohbet geçmişi ve koşullu üretim rehberlerini yeniden kullanır. Sağlayıcıya göre mesaj ve araç şeması dönüştürülür; bütün promptlar her istekte gönderilmez.
- Provider Router: açık kullanıcı seçimi, model yetenekleri ve yapılandırılmış politika üzerinden sağlayıcı seçer.
- Provider Adapter: yerel llama-server, OpenAI, Gemini, Anthropic, OpenRouter ve özel uyumlu endpoint için ortak streaming, tool calling, usage, cancellation ve hata sözleşmesi. Sağlayıcıların farklı mesaj/araç formatları adaptörde ele alınır.
- Tool Executor: mevcut üretim, dosya, kuyruk ve otonom görev araçları; gelecekte Production Engine. Yetki ve argüman doğrulaması backend'de kalır. LLM doğrudan dosya sistemine veya GPU'ya erişmez.

## Kullanıcı deneyimi
Sistem sayfasında isteğe bağlı sağlayıcı yapılandırması, API anahtarı, model ve bağlantı testi. Sohbet ekranında model seçimi, aktif sağlayıcı göstergesi, kullanım/maliyet bilgisi. Yerel model çalışmaya devam eder; API anahtarı zorunlu değildir.

## Güvenlik ve gizlilik
- Yalnızca resmi API kimlik doğrulaması; ChatGPT web oturum tokenları kullanılmaz. ChatGPT aboneliği API kredisi anlamına gelmez.
- Anahtarlar backend tarafında güvenli saklanır; frontend, localStorage, Git, log ve promptlara yazılmaz. API yanıtlarında maskelenir.
- Public modda yönetici yetkisi ve kullanıcı/oturum bazlı erişim izolasyonu; anahtarlar diğer kullanıcılara açılmaz.
- Harici sağlayıcıya gönderilen hafıza, dosya, görsel ve proje bağlamı kullanıcı kontrolünde olmalı. Gizli bilgiler filtrelenmeli; dosya erişimi kapsamlı ve yetkili araçlarla sınırlanmalı.
- Özel endpoint için SSRF ve ağ erişim politikası; TLS ve açık kullanıcı yapılandırması.
- Tool calling doğrulaması, idempotency, mevcut otonom görev gating ve GPU handoff kuralları korunur. Sağlayıcı değişimi çift üretime yol açmamalı.

## Maliyet ve kaynak yönetimi
Mevcut token optimizasyonları korunur: koşullu rehber ve araç şemaları, bağlam bütçesi, sağlayıcıya uygun cache. Kullanım metrikleri ve maliyet tahmini sağlayıcı bazında tutulur; bütçe ve rate limit seçenekleri değerlendirilir. Harici LLM yerel GPU belleği tüketmez; ancak ağ gecikmesi ve servis hataları mümkündür.

## Gelecekte Hybrid Mode
Kullanıcının açık izniyle GPU meşgulken veya seçili karmaşık görevlerde harici sağlayıcı kullanılabilir. Sessiz ücretli fallback yapılmaz. Yerel/harici geçişte sohbet bağlamı korunur; yetenek farkları açıkça gösterilir.

## Önerilen uygulama sırası
1. Mevcut LLM, context builder, streaming ve tool executor altyapısını incele; ortak adaptör sözleşmesini belirle.
2. Yerel adaptör ile mevcut davranışı koru; ilk harici sağlayıcıyı ekle ve test et.
3. Güvenli ayarlar, model seçici, streaming, tool calling ve kullanım ölçümü.
4. Diğer sağlayıcılar, hata/iptal/retry, public mod güvenlik testleri.
5. İsteğe bağlı Hybrid Mode ve Production Engine entegrasyonu.

Production Engine'den önce sağlayıcı soyutlamasının yapılması önerilir. Bkz. [Production Engine mimarisi](production-engine-architecture.md).

## Açık konular
Mevcut repo altyapısı bu öneri için henüz incelenmedi. Kesin adaptör şeması, secret storage yöntemi, sağlayıcı sırası ve public mod kimlik modeli uygulama öncesi doğrulanmalı. Bu doküman uygulama veya test sonucu değildir.
