import { translateUi as catalogText } from "../../utils/translate";
import { useTranslation } from "react-i18next";
// Yeniden başlatma düğmeleri: her şey, sadece web, sadece ComfyUI.
// "Her şeyi kapat" yalnız PC'nin kendisinden açılınca görünür.
import { Box, Button, Typography, SvgIcon } from "@mui/material";
import { RotateCw, AppWindow, Power } from "lucide-react";
import { useState } from "react";
import { showNotification, confirmAction } from "../../state/notifications";
import { useStudioStatus } from "../../state/status";
import {
  restartComfy,
  restartEverything,
  restartWebOnly,
  shutDownEverything,
  waitForServer,
} from "./api";

const IS_THIS_PC = ["127.0.0.1", "localhost"].includes(location.hostname);

type Restarting = "everything" | "web";

function restartQuestion(which: Restarting, jobRunning: boolean) {
  const jobNote = jobRunning
    ? "Çalışan iş web açılınca kendiliğinden yeniden başlar; sıra korunur. "
    : "";
  if (which === "web") {
    return `${jobNote}Sadece web yeniden açılsın mı? ComfyUI ve bekçi çalışmaya devam eder.`;
  }
  return `${jobNote}Bekçi, web ve ComfyUI kapatılıp yeniden açılsın mı?`;
}

// Yeniden başlatmayı ister; sunucu kabul ederse true
async function requestRestart(which: Restarting, jobRunning: boolean) {
  const ok = await confirmAction(restartQuestion(which, jobRunning), catalogText("additional.212c3b2c3360"));
  if (!ok) return false;

  try {
    await (which === "web" ? restartWebOnly() : restartEverything());
    return true;
  } catch (error) {
    showNotification((error as Error).message, true);
    return false;
  }
}

async function restartComfyOnly(jobRunning: boolean) {
  const jobNote = jobRunning
    ? "Çalışan iş durur (sonra kaldığı yerden devam edebilirsin). "
    : "";
  const ok = await confirmAction(
    `${jobNote}ComfyUI ve bekçi kapatılıp yeniden açılsın mı?`,
    catalogText("additional.212c3b2c3360"),
  );
  if (!ok) return;

  try {
    await restartComfy();
    showNotification(catalogText("additional.62fe53c85315"));
  } catch (error) {
    showNotification((error as Error).message, true);
  }
}

function useRestart() {
  const [restarting, setRestarting] = useState<Restarting | null>(null);
  const jobRunning = useStudioStatus((s) => !!s.d?.calisiyor);

  const restart = async (which: Restarting) => {
    if (!(await requestRestart(which, jobRunning))) return;

    // Eski sunucu kapanınca yenisi cevap verene kadar bekle, sonra sayfayı yenile
    setRestarting(which);
    const back = await waitForServer({ maxSeconds: 120, initialDelayMs: 6000 });
    if (back) {
      location.reload();
      return;
    }
    setRestarting(null);
    showNotification(
      "Web 2 dakikada geri gelmedi; PC'de 2D Studio penceresine bak.",
      true,
    );
  };

  return {
    restarting,
    restart,
    restartComfyOnly: () => restartComfyOnly(jobRunning),
  };
}

async function shutDown() {
  const ok = await confirmAction(
    catalogText("additional.0d2943272936"),
    "Hepsini kapat",
    true,
  );
  if (!ok) return;

  try {
    await shutDownEverything();
    showNotification(
      catalogText("additional.e02b7f80ab2f"),
    );
  } catch (error) {
    showNotification((error as Error).message, true);
  }
}

export function RestartPanel() {
  const { t } = useTranslation();
  const { restarting, restart, restartComfyOnly } = useRestart();
  const controls = [
    { title: "ComfyUI", detail: "Motoru yeniden başlat", icon: <SvgIcon sx={{fontSize:24}}><path d="M3 9H6L9 5H16L19 9H22V17H18L15 20H8L3 15Z M9 5V2 M6 2H15 M3 11H1V15H3 M22 10H24V16H22" fill="none" stroke="currentColor" strokeWidth="1.6"/><path d="M12 8L9 13H13L11 17L17 11H13L15 8Z"/></SvgIcon>, action: restartComfyOnly, color: "text.primary" },
    { title: "Web", detail: "Web sunucusunu yeniden başlat", icon: <AppWindow size={24}/>, action: () => restart("web"), color: "text.primary" },
    { title: "Her şeyi yeniden başlat", detail: "Tüm servisleri yeniden başlat", icon: <RotateCw size={24}/>, action: () => restart("everything"), color: "warning.main" },
    { title: "Her şeyi kapat", detail: "Tüm servisleri durdur", icon: <Power size={24}/>, action: shutDown, color: "error.main" },
  ];
  return <Box sx={{py:1}}> 
    <Box sx={{display:"flex",alignItems:"center",gap:2,mb:1.5}}><Typography variant="label">{t("system.engineControl")}</Typography><Box sx={{flex:1,height:"1px",bgcolor:"divider"}}/><Typography variant="caption">{t("system.manualOverride")}</Typography></Box>
    <Box sx={{display:"grid",gridTemplateColumns:"repeat(2,minmax(0,1fr))", "@container system (min-width: 880px)":{gridTemplateColumns:"repeat(4,minmax(0,1fr))"},gap:1}}>
      {controls.map((c,i) => <Button key={c.title} variant="outlined" disabled={i===3?!IS_THIS_PC:restarting!==null} onClick={c.action} sx={{display:"flex",flexDirection:"row",alignItems:"center",justifyContent:"flex-start",textAlign:"left",p:1.25,gap:1,minHeight:58,borderRadius:0,color:c.color,borderColor:i<2?"divider":c.color,bgcolor:i===3?"var(--legacy-rgb-rgba-255-46-99-p09)":i===2?"var(--legacy-rgb-rgba-210-160-80-p07)":"transparent",textTransform:"none"}}>
        <Box sx={{display:"flex",flexShrink:0}}>{c.icon}</Box><Box sx={{minWidth:0}}><Typography sx={{fontSize:13,fontWeight:650,display:"block"}}> {(i===1&&restarting==="web")||(i===2&&restarting==="everything")?t("ui.restarting"):c.title}</Typography>
        <Typography variant="caption" color="text.secondary">{i===3&&!IS_THIS_PC?t("ui.onlyAvailableOnTheHostPc"):c.detail}</Typography></Box>
      </Button>)}
    </Box>
  </Box>;
}
