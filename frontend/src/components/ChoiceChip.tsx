import { Chip } from "@mui/material";

// Secenek cipi: seciliyse dolu ve vurgulu, degilse cerceveli
export function ChoiceChip({
  label,
  secili: selected,
  onClick,
  title,
  disabled,
}: {
  label: string;
  secili: boolean;
  onClick: () => void;
  title?: string;
  disabled?: boolean;
}) {
  return (
    <Chip
      size="small"
      label={label}
      title={title}
      color={selected ? "primary" : "default"}
      variant={selected ? "filled" : "outlined"}
      onClick={onClick}
      disabled={disabled}
    />
  );
}
