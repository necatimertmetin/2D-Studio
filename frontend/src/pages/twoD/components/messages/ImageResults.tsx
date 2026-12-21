import { useTranslation } from "react-i18next";
// TwoD'nın görsel arama sonuçları:
// TwoD'nın [[image N]] ile cevabına yerleştirdikleri metnin içinde görünür (birden fazlası Pinterest düzeninde),
// kalanlar sonda küçük bir galeride durur. Görseller kırpılmaz. Tıklayınca büyük görüntüleyicide açılır (oklarla gezilir).
import { Box, IconButton, Typography } from "@mui/material";
import { ExternalLink } from "lucide-react";
import { useState } from "react";
import { keyByContent } from "../../../../lib/keys";
import { useMediaViewer } from "../../../media/media";
import type { WebResult } from "../../types";
import { hostName, isWebUrl } from "../../utils/web";
import { Masonry } from "./Masonry";

const fullImage = (r: WebResult) =>
  isWebUrl(r.image_url) ? r.image_url : r.image;

// Görüntüleyici tüm görselleri sırayla gezer
export function useOpenImage(results: WebResult[]) {
  const openViewer = useMediaViewer((s) => s.ac);
  const items = results.map((r) => ({
    url: fullImage(r) ?? "",
    ad: r.title || hostName(r.url ?? ""),
    video: false,
  }));
  return (index: number) => openViewer(items, index);
}

// Tam boy görsel yüklenemezse (sıcak bağlantı engeli vb.) önizlemeye, o da olmazsa gizlenir
function useImageSource(result: WebResult) {
  const [step, setStep] = useState(0);
  const sources = [fullImage(result), result.image].filter(isWebUrl);
  return {
    src: sources[step],
    onError: () => setStep((s) => s + 1),
  };
}

function SourceLink({ result }: Readonly<{ result: WebResult }>) {
  return (
    <Box
      component="a"
      href={result.url}
      target="_blank"
      rel="noopener noreferrer"
      sx={{
        display: "inline-flex",
        alignItems: "center",
        gap: 0.5,
        fontSize: 11.5,
        color: "text.secondary",
        textDecoration: "none",
        "&:hover": { color: "primary.main" },
      }}
    >
      {hostName(result.url ?? "")}
      <ExternalLink size={11} />
    </Box>
  );
}

// Görselin köşesindeki numara (TwoD metinde "görsel 5" diye anabiliyor)
function NumberBadge({ number }: Readonly<{ number: number }>) {
  return (
    <Box
      component="span"
      sx={{
        position: "absolute",
        top: 6,
        left: 6,
        px: 0.75,
        borderRadius: "6px",
        fontSize: 11,
        fontWeight: 700,
        color: "var(--legacy-hex-fff)",
        bgcolor: "var(--legacy-rgb-rgba-0-0-0-p6)",
        pointerEvents: "none",
      }}
    >
      {number}
    </Box>
  );
}

// Pinterest kartı: görsel doğal oranında, altta site adı, köşede kaynak bağlantısı
function PinCard({
  result,
  number,
  onOpen,
  reportRatio,
}: Readonly<{
  result: WebResult;
  number?: number;
  onOpen: () => void;
  reportRatio: (ratio: number) => void;
}>) {
  const { src, onError } = useImageSource(result);
  if (!src) return null;

  const failed = () => {
    onError();
    reportRatio(0);
  };

  return (
    <Box
      sx={{
        position: "relative",
        borderRadius: "10px",
        overflow: "hidden",
        bgcolor: "surface.s2",
        "&:hover .twod-pin-info": { opacity: 1 },
      }}
    >
      <Box
        component="img"
        src={src}
        alt={result.title ?? ""}
        title={result.title}
        loading="lazy"
        referrerPolicy="no-referrer"
        onLoad={(e) => {
          const img = e.currentTarget;
          reportRatio(img.naturalWidth / (img.naturalHeight || 1));
        }}
        onError={failed}
        onClick={onOpen}
        sx={{ width: "100%", display: "block", cursor: "zoom-in" }}
      />
      {number !== undefined && <NumberBadge number={number} />}
      <Box
        className="twod-pin-info"
        sx={{
          position: "absolute",
          inset: "auto 0 0 0",
          display: "flex",
          alignItems: "center",
          gap: 0.5,
          p: 0.75,
          pl: 1,
          opacity: { xs: 1, md: 0.85 },
          transition: "opacity .15s",
          color: "var(--legacy-hex-fff)",
          background: "linear-gradient(transparent, var(--legacy-rgb-rgba-0-0-0-p7))",
        }}
      >
        <Typography noWrap sx={{ flex: 1, fontSize: 10.5, opacity: 0.85 }}>
          {hostName(result.url ?? "")}
        </Typography>
        <IconButton
          component="a"
          href={result.url}
          target="_blank"
          rel="noopener noreferrer"
          size="small"
          aria-label={`Kaynak: ${hostName(result.url ?? "")}`}
          sx={{ width: 22, height: 22, color: "var(--legacy-hex-fff)" }}
        >
          <ExternalLink size={12} />
        </IconButton>
      </Box>
    </Box>
  );
}

// Cevabın içindeki tek görsel: büyük ve doğal oranında
function SingleImage({
  result,
  number,
  onOpen,
}: Readonly<{ result: WebResult; number: number; onOpen: () => void }>) {
  const { src, onError } = useImageSource(result);
  if (!src) return null;

  return (
    <Box sx={{ my: 0.5 }}>
      <Box
        sx={{ position: "relative", display: "inline-block", maxWidth: "100%" }}
      >
        <Box
          component="img"
          src={src}
          alt={result.title ?? ""}
          title={result.title}
          loading="lazy"
          referrerPolicy="no-referrer"
          onError={onError}
          onClick={onOpen}
          sx={{
            display: "block",
            maxWidth: "100%",
            maxHeight: 380,
            borderRadius: "10px",
            cursor: "zoom-in",
          }}
        />
        <NumberBadge number={number} />
      </Box>
      <SourceLink result={result} />
    </Box>
  );
}

// Cevabın içindeki görseller: tek görsel büyük, birden fazlası Pinterest düzeninde
export function InlineImages({
  results,
  indices,
  onOpen,
}: Readonly<{
  results: WebResult[];
  // 1'den başlayan numaralar
  indices: number[];
  onOpen: (index: number) => void;
}>) {
  const shown = indices.filter((n) => results[n - 1]);
  if (shown.length === 0) return null;

  if (shown.length === 1) {
    const n = shown[0];
    return (
      <SingleImage
        result={results[n - 1]}
        number={n}
        onOpen={() => onOpen(n - 1)}
      />
    );
  }

  const items = keyByContent(shown, String).map(({ item: n, key }) => ({
    key,
    render: (reportRatio: (ratio: number) => void) => (
      <PinCard
        result={results[n - 1]}
        number={n}
        onOpen={() => onOpen(n - 1)}
        reportRatio={reportRatio}
      />
    ),
  }));
  return <Masonry items={items} minColumnWidth={170} />;
}

// Cevapta yer almayan görseller: küçük Pinterest galerisi
export function ImageGallery({
  results,
  skip,
  onOpen,
}: Readonly<{
  results: WebResult[];
  // Cevapta yerleştirilen görsellerin 1'den başlayan numaraları
  skip: Set<number>;
  onOpen: (index: number) => void;
}>) {
  const { t: translateUi } = useTranslation();
  const rest = results
    .map((result, index) => ({ result, index }))
    .filter(({ index }) => !skip.has(index + 1));
  if (rest.length === 0) return null;

  const items = keyByContent(rest, ({ result }) => result.image ?? "").map(
    ({ item, key }) => ({
      key,
      render: (reportRatio: (ratio: number) => void) => (
        <PinCard
          result={item.result}
          onOpen={() => onOpen(item.index)}
          reportRatio={reportRatio}
        />
      ),
    }),
  );

  return (
    <Box sx={{ mt: 1.5 }}>
      {skip.size > 0 && (
        <Typography variant="caption" component="div" sx={{ mb: 0.75 }}>
          {translateUi("ui.otherResults")}
        </Typography>
      )}
      <Masonry items={items} minColumnWidth={skip.size > 0 ? 120 : 160} />
    </Box>
  );
}
