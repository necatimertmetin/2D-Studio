// Sunucudan id'siz gelen listeler (mesajlar, adımlar, kayıt satırları) için React anahtarı.
// Anahtar içerikten üretilir; aynı içerik tekrar ederse sonuna kaçıncı olduğu eklenir.
// Böylece liste başına eleman eklense de kutular karışmaz.
export function keyByContent<T>(
  items: readonly T[],
  contentOf: (item: T) => string,
) {
  const seen = new Map<string, number>();

  return items.map((item) => {
    const content = contentOf(item);
    const count = seen.get(content) ?? 0;
    seen.set(content, count + 1);

    const key = count === 0 ? content : `${content}#${count}`;
    return { item, key };
  });
}
