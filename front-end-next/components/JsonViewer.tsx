type JsonViewerProps = {
  data: unknown
  level?: number
}

function JsonValue({ value, level }: { value: unknown; level: number }) {
  if (value === null) return <span className="text-slate-500">null</span>
  if (typeof value === 'string') return <span className="text-emerald-700">&quot;{value}&quot;</span>
  if (typeof value === 'number') return <span className="text-violet-700">{value}</span>
  if (typeof value === 'boolean') return <span className="text-amber-700">{String(value)}</span>
  if (Array.isArray(value)) return <JsonCollection values={value} level={level} array />
  if (typeof value === 'object') return <JsonCollection values={Object.entries(value as Record<string, unknown>)} level={level} />
  return <span className="text-slate-500">{String(value)}</span>
}

function JsonCollection({ values, level, array = false }: { values: unknown[]; level: number; array?: boolean }) {
  const open = array ? '[' : '{'
  const close = array ? ']' : '}'
  if (values.length === 0) return <span className="text-violet-500">{open}{close}</span>
  return <span className="block"><span className="text-violet-500">{open}</span><span className="block" style={{ paddingLeft: `${(level + 1) * 1.25}rem` }}>{values.map((entry, index) => { const [key, value] = array ? [null, entry] : entry as [string, unknown]; return <span key={index} className="block"><>{key !== null && <span className="text-blue-700">&quot;{key}&quot;</span>}{key !== null && <span className="text-slate-500">: </span>}<JsonValue value={value} level={level + 1} />{index < values.length - 1 && <span className="text-slate-500">,</span>}</></span>})}</span><span className="text-violet-500">{close}</span></span>
}

/** Visualização recursiva de JSON com sintaxe cromática e recuo por nível. */
export function JsonViewer({ data, level = 0 }: JsonViewerProps) {
  return <pre className="overflow-auto rounded-lg border border-slate-200 bg-slate-50 p-4 font-mono text-xs leading-6 text-ink"><JsonValue value={data} level={level} /></pre>
}
