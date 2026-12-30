// Shown when the backend returned built-in advice instead of AI output.
export default function SampleAdviceTag({ advice }) {
  if (advice?.source !== 'placeholder') return null;
  return (
    <span
      title="AI is unavailable, so this is built-in sample advice."
      className="whitespace-nowrap rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800"
    >
      Sample advice
    </span>
  );
}
