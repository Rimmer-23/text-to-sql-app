import { DiceIcon } from "./icons";

interface SampleDataButtonProps {
  className: string;
  busy: boolean;
  onCreate: () => void;
}

/** Tables on a random topic, invented by the AI: something to ask about without any files. */
export function SampleDataButton({ className, busy, onCreate }: SampleDataButtonProps) {
  return (
    <button
      type="button"
      className={className}
      title="Invents tables on a random topic. Replaces the previous sample data, not your files."
      disabled={busy}
      onClick={onCreate}
    >
      <DiceIcon />
      Create sample data
    </button>
  );
}
