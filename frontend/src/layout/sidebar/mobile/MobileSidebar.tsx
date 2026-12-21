import { Badge, Box, Button, Drawer, Typography } from "@mui/material";
import { MoreHorizontal } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Stack } from "../../../components/Stack";
import { NAV } from "../../../router/navigationItems";
import { navigateToSection } from "../../../router/navigate";
import { useUi } from "../../../state/ui";
import { ExtensionDownloadLink } from "../../ExtensionDownload";

export function MobileSidebar({ sirada: queued, daha, setDaha }: { sirada: number; daha: boolean; setDaha: (open: boolean) => void }) {
  const { t } = useTranslation();
  const ui = useUi();
  return (
    <>
<Stack
            component="nav"
            direction="row"
            sx={{
              borderTop: 1,
              borderColor: "divider",
              bgcolor: "surface.s1",
              pb: "env(safe-area-inset-bottom)",
              flexShrink: 0,
            }}
          >
            {[
              ...NAV.filter((n) =>
                ["2d", "olustur", "kuyruk", "medya"].includes(n.id),
              ),
              {
                id: "daha" as const,

                ikon: <MoreHorizontal size={20} />,
                tus: "",
              },
            ].map((n) => {
              const active =
                n.id === "daha"
                  ? ["lora", "sistem"].includes(ui.section)
                  : ui.section === n.id;
              return (
                <Box
                  key={n.id}
                  component="button"
                  onClick={() =>
                    n.id === "daha" ? setDaha(true) : navigateToSection(n.id)
                  }
                  sx={{
                    all: "unset",
                    flex: 1,
                    height: 60,
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "center",
                    justifyContent: "center",
                    gap: 0.5,
                    color: active ? "primary.main" : "text.secondary",
                  }}
                >
                  <Badge
                    color="primary"
                    badgeContent={n.id === "kuyruk" ? queued : 0}
                  >
                    {n.ikon}
                  </Badge>
                  <Typography sx={{ fontSize: 11, fontWeight: 600 }}>
                    {t(`nav.${n.id}`)}
                  </Typography>
                </Box>
              );
            })}
          </Stack>
<Drawer
        anchor="bottom"
        open={daha}
        onClose={() => setDaha(false)}
        slotProps={{
          paper: { sx: { borderRadius: "14px 14px 0 0", p: 3, pb: 5 } },
        }}
      >
        <Box
          sx={{
            width: 36,
            height: 4,
            borderRadius: 2,
            bgcolor: "surface.s4",
            mx: "auto",
            mb: 3,
          }}
        />
        {NAV.filter((n) => ["lora", "sistem"].includes(n.id)).map(
          (n) => (
            <Button
              key={n.id}
              fullWidth
              variant={ui.section === n.id ? "subtle" : "ghost"}
              startIcon={n.ikon}
              onClick={() => {
                navigateToSection(n.id);
                setDaha(false);
              }}
              sx={{ justifyContent: "flex-start", minHeight: 52, fontSize: 15 }}
            >
              {t(`nav.${n.id}`)}
            </Button>
          ),
        )}
        <ExtensionDownloadLink onClick={() => setDaha(false)} />
      </Drawer>
    </>
  );
}
