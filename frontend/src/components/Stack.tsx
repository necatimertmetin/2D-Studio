// MUI v9 Stack sistem prop'larini (alignItems, gap...) kaldirdi; bu ince sarmalayici onlari sx'e tasir.
import { Stack as MStack, type StackProps } from "@mui/material";
import type { CSSProperties, ElementType } from "react";

type R<T> = T | Partial<Record<"xs" | "sm" | "md" | "lg" | "xl", T>>;
export type ZStackProps = StackProps & {
  alignItems?: R<CSSProperties["alignItems"]>;
  justifyContent?: R<CSSProperties["justifyContent"]>;
  gap?: R<number | string>;
  flexWrap?: R<CSSProperties["flexWrap"]>;
  component?: ElementType;
};
export function Stack({
  alignItems,
  justifyContent,
  gap,
  flexWrap,
  sx,
  ...p
}: ZStackProps) {
  return (
    <MStack
      {...p}
      sx={{ alignItems, justifyContent, gap, flexWrap, ...(sx as object) }}
    />
  );
}
