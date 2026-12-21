import { Box } from "@mui/material";
import { TwoColumnLayout } from "./components/ProductionCard";
import { CreativeWorkspace } from "./CreativeWorkspace";
import { GenerationCore } from "./GenerationCore";
import { useImageGeneration } from "./useImageGeneration";

export function ImageForm() {
  const generation = useImageGeneration();
  return (
    <Box sx={{
      "& .MuiButton-root": { fontFamily: "inherit", fontStyle: "normal" },
      "& .MuiButton-containedPrimary": { clipPath: "none", backgroundImage: "none", fontStyle: "normal" },
      "& .MuiOutlinedInput-root": { borderRadius: 1 },
    }}>
    <TwoColumnLayout
      sol={<CreativeWorkspace uretim={generation} />}
      sag={<GenerationCore uretim={generation} />}
    />
    </Box>
  );
}
