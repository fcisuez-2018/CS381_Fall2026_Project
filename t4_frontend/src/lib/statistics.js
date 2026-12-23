// equal width bins, the max goes in the last one
export function histogram(values, count) {
  if (values.length === 0) return []
  const low = Math.min(...values)
  const high = Math.max(...values)
  if (low === high) return [{ from: low, to: high, count: values.length }]
  const width = (high - low) / count
  const bins = Array.from({ length: count }, (_, i) => ({ from: low + i * width, to: low + (i + 1) * width, count: 0 }))
  for (const value of values) bins[Math.min(count - 1, Math.floor((value - low) / width))].count += 1
  return bins
}
