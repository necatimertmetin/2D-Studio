import { translateUi as localizeReview } from "../../../utils/translate";
import { Box } from "@mui/material";
import { Fragment, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const IMAGE_TOKEN = /\[\[\s*(?:image|görsel|resim)\s*(\d+)\s*\]\]/gi;
export function placedImages(text: string) {
  return new Set([...text.matchAll(IMAGE_TOKEN)].map((m) => Number(m[1])));
}
type RenderImage = (indices: number[]) => ReactNode;

// Preserve existing search-image groups; never split fenced or inline code.
function segments(text: string) {
  const parts: { text?: string; indices?: number[] }[] = [];
  const tokens = /(```[\s\S]*?(?:```|$)|~~~[\s\S]*?(?:~~~|$)|`+[^\n]*?`+)|(\[\[\s*(?:image|görsel|resim)\s*(\d+)\s*\]\])/gi;
  let start = 0;
  for (const m of text.matchAll(tokens)) {
    if (!m[2]) continue;
    const at = m.index ?? 0;
    const before = text.slice(start, at);
    const last = parts[parts.length - 1];
    if (!before.trim() && last?.indices) last.indices.push(Number(m[3]));
    else {
      if (before.trim()) parts.push({ text: before });
      parts.push({ indices: [Number(m[3])] });
    }
    start = at + m[0].length;
  }
  if (text.slice(start).trim()) parts.push({ text: text.slice(start) });
  return parts;
}

export function Markdown({ text, color = "text.primary", renderImage }: Readonly<{
  text: string; color?: string; renderImage?: RenderImage;
}>) {
  return <Box className="cl-markdown cl-gfm" sx={{ color, minWidth: 0 }}>
    {segments(text).map((part, i) => part.indices ? (
      <Fragment key={i}>{renderImage?.(part.indices)}</Fragment>
    ) : (
      <ReactMarkdown key={i} remarkPlugins={[remarkGfm]} skipHtml components={{
        a: ({ node: _node, ...props }) => <a {...props} target="_blank" rel="noopener noreferrer" />,
        table: ({ node: _node, ...props }) => <div className="cl-md-table-wrap"><table {...props} /></div>,
        img: ({ alt }) => <span>{alt || localizeReview("reviewedUi.5037cbbcfcd3")}</span>,
      }}>{part.text ?? ""}</ReactMarkdown>
    ))}
  </Box>;
}
