# 2D Studio · Toplu görsel üretim rehberi

Harici bir dil modelinden toplu üretim tarifleri oluşturmasını isterken kullanılabilecek genel JSON biçimi. Kurulu modeller ve LoRA kataloğu her kullanıcıda farklıdır.

```json
{
  "isler": [
    {
      "prompt": "A candid photograph of a ceramic cup on a wooden table, soft window light.",
      "boyut": "4:3",
      "adet": 2,
      "seed": 123456,
      "loralar": []
    }
  ]
}
```

## Alanlar

| Alan | Açıklama |
|---|---|
| `isler` | Üretim tarifleri listesi |
| `prompt` | Görsel açıklaması |
| `boyut` | En-boy oranı, örneğin `4:3`, `9:16`, `1:1` |
| `adet` | Aynı tarif için çıktı sayısı |
| `seed` | İsteğe bağlı başlangıç seed değeri |
| `loralar` | İsteğe bağlı LoRA dosyaları ve güçleri |
| `mp` | İsteğe bağlı megapiksel değeri |
| `model` | İsteğe bağlı model seçimi |

LoRA kaydı örneği: `{"dosya":"example.safetensors","guc":0.8}`. Bu dosya adı yalnızca örnektir; gerçek katalogdan doğrulanmalıdır.

## Prompt hazırlama

- Modelin desteklediği dil ve prompt biçimini kullan.
- LoRA tetiklerini yalnızca ilgili LoRA belgeleri veya yerel katalog doğruluyorsa ekle.
- Kişi LoRA'sının öğrendiği kimliği gereksiz yere tekrar tarif etme; sahne, poz, ışık ve kompozisyonu açıkla.
- Çelişen LoRA ve prompt talimatlarından kaçın. Güç değerlerini küçük kontrollü denemelerle belirle.
- Gereksiz uzun promptlardan kaçının.
- JSON dışında açıklama istemiyorsan bunu dil modeline açıkça belirt.

## API

Mevcut uyumluluk uçları `POST /api/duzenle_toplu` ve `GET /api/gorsel_loralar` olarak belgelenmiştir. Güncel rota, alan sınırları ve model desteği için çalışan Studio'nun http://localhost/api/v1/docs sayfasını ve arayüzünü esas al. Bu rehber sabit bir yerel model kataloğu veya donanım profili içermez.
