import { useState } from "react";
import Stage from "./components/Stage";

const PARTS = [
  { key: "a", name: "Wing", note: "silk over cane ribs, after a bat’s" },
  { key: "b", name: "Wrist", note: "lets the tip fold on the upstroke" },
  { key: "c", name: "Windlass", note: "hand cranks haul the wings up" },
  { key: "d", name: "Pedals", note: "the legs pull them down again" },
  { key: "e", name: "Tail", note: "a fan rudder worked by cords" },
  { key: "f", name: "Head yoke", note: "where the pilot steers it" },
];
const LABELS = PARTS.map((part) => part.key);

const prefersStill =
  typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const endLabel =
  "eyebrow flex h-11 min-w-14 items-center justify-center rounded-sm px-1 transition-colors hover:text-sanguine";

export default function App() {
  /** 0 = pen drawing, 100 = built machine. */
  const [built, setBuilt] = useState(0);
  const [playing, setPlaying] = useState(!prefersStill);
  const [hovered, setHovered] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string | null>(null);
  const active = hovered ?? pinned;
  const [turned, setTurned] = useState(false);

  return (
    <main className="sheet relative h-dvh w-full overflow-hidden text-ink">
      <Stage ink={1 - built / 100} playing={playing} active={active} labels={LABELS} />

      <header className="halo pointer-events-none absolute left-5 top-5 max-w-[19rem] sm:left-8 sm:top-7 sm:max-w-sm lg:left-14 lg:top-11 lg:max-w-[21rem]">
        <p className="eyebrow">Paris Manuscript B, f. 74v · c. 1488</p>
        <h1 className="mt-1.5 font-display text-[clamp(2.9rem,6.2vw,5.75rem)] italic leading-[0.92] lg:mt-3">
          Ornithopter
        </h1>
        <p className="mt-2.5 text-[1.0625rem] leading-[1.35] text-ink-soft lg:mt-4 lg:text-[1.1875rem] [@media(max-height:560px)]:hidden">
          Leonardo da Vinci’s “great bird”, a machine for flying on beating wings. The pilot lies face down and works it
          with arms and legs.
        </p>
      </header>

      <aside className="absolute right-12 top-10 hidden w-[17.5rem] xl:block [@media(max-height:680px)]:hidden">
        <button
          type="button"
          aria-pressed={turned}
          onClick={() => setTurned((value) => !value)}
          className="mirror-note block w-full cursor-pointer text-left"
        >
          <span className="mirror font-hand text-[2rem] font-bold leading-[0.95]">
            “A bird is an instrument working according to mathematical law, which instrument it is within the capacity
            of man to reproduce with all its movements.”
          </span>
        </button>
        <p className="halo mt-2 text-[0.9375rem] italic leading-snug text-ink-soft">
          Codex Atlanticus, f. 161 r-a. Leonardo wrote in mirror script; hover or press to turn it round.
        </p>
      </aside>

      <div className="pointer-events-none absolute inset-x-5 bottom-4 flex flex-col gap-3 sm:inset-x-8 sm:bottom-6 lg:inset-x-14 lg:bottom-9 lg:flex-row lg:items-end lg:gap-12">
        <ol
          aria-label="Parts of the machine"
          className="halo grid grid-cols-2 gap-x-5 lg:block lg:w-[21rem] lg:shrink-0 [@media(max-height:560px)]:hidden"
        >
          {PARTS.map((part) => (
            <li key={part.key}>
              <button
                type="button"
                aria-pressed={pinned === part.key}
                onClick={() => setPinned((key) => (key === part.key ? null : part.key))}
                onPointerEnter={(event) => {
                  if (event.pointerType === "mouse") setHovered(part.key);
                }}
                onPointerLeave={() => setHovered(null)}
                onFocus={(event) => {
                  if (event.currentTarget.matches(":focus-visible")) setHovered(part.key);
                }}
                onBlur={() => setHovered(null)}
                className="pointer-events-auto flex min-h-10 w-full cursor-pointer items-center gap-2 rounded-sm text-left lg:min-h-0 lg:py-[0.15rem]"
              >
                <span
                  className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full font-display text-[1.375rem] italic leading-none text-sanguine ring-[1.5px] ring-inset transition-shadow ${
                    pinned === part.key ? "ring-sanguine" : "ring-transparent"
                  }`}
                >
                  <span className="-mt-1">{part.key}</span>
                </span>
                <span className="text-[1.0625rem] leading-snug">
                  <span className={`font-medium transition-colors ${active === part.key ? "text-sanguine" : ""}`}>
                    {part.name}
                  </span>
                  <span className="hidden text-ink-soft lg:inline">, {part.note}</span>
                </span>
              </button>
            </li>
          ))}
        </ol>

        <div className="pointer-events-auto w-full lg:flex lg:flex-1 lg:justify-center">
          <div className="halo w-full lg:max-w-[27rem]">
            <div className="flex items-center gap-1">
              <button type="button" onClick={() => setBuilt(0)} className={endLabel}>
                Drawn
              </button>
              <div className="relative h-11 flex-1">
                <div aria-hidden="true" className="rule" />
                <input
                  type="range"
                  min={0}
                  max={100}
                  step={1}
                  value={built}
                  onChange={(event) => setBuilt(Number(event.target.value))}
                  aria-label="Rendering, from ink drawing to built machine"
                  aria-valuetext={built < 4 ? "Ink drawing" : built > 96 ? "Built machine" : `${built}% built`}
                  className="ink-range"
                />
              </div>
              <button type="button" onClick={() => setBuilt(100)} className={endLabel}>
                Built
              </button>
            </div>

            <div className="mt-1 flex items-center justify-between gap-4">
              <button
                type="button"
                onClick={() => setPlaying((value) => !value)}
                className="flex h-11 shrink-0 items-center gap-2.5 rounded-full border border-ink px-5 text-[1.0625rem] leading-none transition-colors hover:bg-ink hover:text-paper-hi active:translate-y-px [text-shadow:none]"
              >
                <svg aria-hidden="true" viewBox="0 0 12 12" className="h-3 w-3 fill-current">
                  {playing ? <path d="M2 1h3v10H2zM7 1h3v10H7z" /> : <path d="M2.5 1 11 6l-8.5 5z" />}
                </svg>
                {playing ? "Rest the wings" : "Beat the wings"}
              </button>
              <p className="text-balance text-right text-[0.9375rem] italic leading-tight text-ink-soft">
                Drag to turn. <span className="sm:hidden">Pinch</span>
                <span className="hidden sm:inline">Scroll</span> to zoom.
              </p>
            </div>
          </div>
        </div>
      </div>
    </main>
  );
}
