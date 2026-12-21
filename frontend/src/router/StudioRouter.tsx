import { lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "../layout/AppShell";
import { DEFAULT_ROUTE } from "./navigationItems";
import { TwoDPage } from "../pages/twoD/TwoDPage";

// Her section ayri parca olarak yuklenir (ilk acilista tek buyuk paket yerine)
const CreatePage = lazy(() =>
  import("../pages/create/CreatePage").then((m) => ({
    default: m.CreatePage,
  })),
);
const LoraPage = lazy(() =>
  import("../pages/lora/LoraPage").then((m) => ({ default: m.LoraPage })),
);
const QueuePage = lazy(() =>
  import("../pages/queue/QueuePage").then((m) => ({
    default: m.QueuePage,
  })),
);
const MediaPage = lazy(() =>
  import("../pages/media/MediaPage").then((m) => ({
    default: m.MediaPage,
  })),
);
const SystemPage = lazy(() =>
  import("../pages/system/SystemPage").then((m) => ({
    default: m.SystemPage,
  })),
);

export function StudioRouter() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route path="2d" element={<TwoDPage />} />
        <Route path="olustur/*" element={<CreatePage />} />
        <Route path="lora/*" element={<LoraPage />} />
        <Route path="kuyruk/*" element={<QueuePage />} />
        <Route path="galeri/*" element={<MediaPage />} />
        <Route path="medya/*" element={<Navigate to="/galeri" replace />} />
        <Route path="sistem/*" element={<SystemPage />} />
        <Route path="*" element={<Navigate to={DEFAULT_ROUTE} replace />} />
      </Route>
    </Routes>
  );
}
