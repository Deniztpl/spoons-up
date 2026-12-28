import { FixedTimeFormDialog } from "../../../components/ui/FixedTimeFormDialog";
import { weekdayForDate } from "../../../lib/calendarTime";
import { type Block, createBlock, deleteBlock, updateBlock } from "../api/blocksApi";

// The slot a new block is for.
export type NewBlockDefaults = {
  scheduledDate: string;
  startTime?: string;
  durationMinutes?: number;
};

type BlockFormDialogProps = {
  // The block to edit, or where a new one starts.
  source: Block | NewBlockDefaults;
  onDone: () => void;
  onClose: () => void;
};

// A block has nothing to plan or check.
export function BlockFormDialog({ source, onDone, onClose }: BlockFormDialogProps) {
  const block = "id" in source ? source : null;

  return (
    <FixedTimeFormDialog
      noun="block"
      hint="Shown every week, with nothing to check off."
      titlePlaceholder="e.g. Sleep"
      deleteHint="It leaves every week. Your tasks stay as they are."
      initial={"id" in source ? blockTime(source) : newBlockTime(source)}
      onSave={({ title, byweekday, startTime, durationMinutes, notify }) => {
        const fields = {
          title,
          byweekday,
          start_time: startTime,
          duration_minutes: durationMinutes,
          notify,
        };
        return block ? updateBlock(block.id, fields) : createBlock(fields);
      }}
      onDelete={block ? () => deleteBlock(block.id) : undefined}
      onDone={onDone}
      onClose={onClose}
    />
  );
}

function blockTime(block: Block) {
  return {
    title: block.title,
    byweekday: block.byweekday,
    startTime: block.start_time,
    durationMinutes: block.duration_minutes,
    notify: block.notify,
  };
}

function newBlockTime({ scheduledDate, startTime = "", durationMinutes = 60 }: NewBlockDefaults) {
  return {
    title: "",
    byweekday: [weekdayForDate(scheduledDate)],
    startTime,
    durationMinutes,
    notify: true,
  };
}
