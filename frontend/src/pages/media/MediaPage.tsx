import { Box } from "@mui/material";
import { useEffect, useLayoutEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { refreshGallery } from "../../state/status";
import { GalleryOutputs } from "./GalleryOutputs";
import { Trash } from "./Trash";
import { undoMoveToTrash, useMediaViewer, type VisibleMedia } from "./media";

export function MediaPage() {
  const konum = useLocation();
  const git = useNavigate();
  const lastPerde = useRef<{ id: string; liste: VisibleMedia[]; i: number } | null>(null);
  useLayoutEffect(() => {
    return useMediaViewer.subscribe((perde, previous) => {
      const id = window.history.state?.usr?.medyaPerde;
      if (perde.i < 0) {
        if (id && id === lastPerde.current?.id) git(-1);
        return;
      }
      if (id && id === lastPerde.current?.id) {
        lastPerde.current = { id, liste: perde.liste, i: perde.i };
      } else if (previous.i < 0) {
        const next = crypto.randomUUID?.() ?? String(Date.now());
        lastPerde.current = { id: next, liste: perde.liste, i: perde.i };
        git(
          { pathname: konum.pathname, search: konum.search, hash: konum.hash },
          { state: { ...konum.state, medyaPerde: next } },
        );
      }
    });
  }, [git, konum]);
  useLayoutEffect(() => {
    const perde = lastPerde.current;
    if (!perde) return;
    if (konum.state?.medyaPerde === perde.id) {
      if (useMediaViewer.getState().i < 0) useMediaViewer.getState().ac(perde.liste, perde.i);
    } else if (useMediaViewer.getState().i >= 0) {
      useMediaViewer.getState().kapat();
    }
  }, [konum]);
  useEffect(() => {
    refreshGallery();
  }, []);
  useEffect(() => {
    // Ctrl+Z: son cope atmayi geri yukler (kisayol.js)
    const k = (e: KeyboardEvent) => {
      if (/INPUT|TEXTAREA/.test((e.target as HTMLElement).tagName)) return;
      if (
        (e.ctrlKey || e.metaKey) &&
        !e.shiftKey &&
        (e.key === "z" || e.key === "Z")
      ) {
        e.preventDefault();
        undoMoveToTrash();
      }
    };
    addEventListener("keydown", k);
    return () => removeEventListener("keydown", k);
  }, []);
  const perdeOpen = useMediaViewer((s) => s.i >= 0);
  return (
    <Box
      sx={{ maxWidth: 1600, mx: "auto" }}
      aria-hidden={perdeOpen || undefined}
    >
      <GalleryOutputs cop={<Trash />} />
    </Box>
  );
}
