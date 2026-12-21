import { Box, Typography } from "@mui/material";
import { Activity } from "lucide-react";
import { navigateToSection } from "../../router/navigate";

export function MobileActivityBar({ calisan: running, sirada: queued }: { calisan: string; sirada: number }) {
  return (
<Box
            component="button"
            onClick={() => navigateToSection("kuyruk")}
            sx={{
              all: "unset",
              cursor: "pointer",
              px: 3.5,
              py: 1.25,
              bgcolor: "surface.s2",
              borderBottom: 1,
              borderColor: "divider",
            }}
          >
            <Typography noWrap sx={{ fontSize: 12.5, fontWeight: 600 }}>
              <Activity
                size={12}
                style={{ verticalAlign: -1, marginRight: 6 }}
              />
              {running}
              {queued ? ` · +${queued} sırada` : ""}
            </Typography>
          </Box>
  );
}
