// csv and png export

// download a file
export function save(name, blob) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

// one csv field, stops excel from running it as a formula
function field(value) {
  if (value === null || value === undefined) return ''
  let text = Array.isArray(value) ? value.join('; ') : String(value)
  if (typeof value !== 'number' && /^[=+\-@]/.test(text)) text = `'${text}`
  return /[",\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text
}

export function toCsv(columns, rows) {
  const head = columns.map((c) => field(c.unit ? `${c.label} (${c.unit})` : c.label))
  return [head, ...rows.map((row) => columns.map((c) => field(row[c.id])))].map((line) => line.join(',')).join('\r\n')
}

export function downloadCsv(name, columns, rows) {
  save(name, new Blob(['\ufeff', toCsv(columns, rows)], { type: 'text/csv' }))
}

// saves the charts as one png
export async function downloadPng(name, element, title, key = []) {
  const charts = [...element.querySelectorAll('.recharts-wrapper > svg')]
  const boxes = charts.map((svg) => svg.getBoundingClientRect())
  const width = Math.max(...boxes.map((b) => b.width)) + 32
  const height = boxes.reduce((sum, b) => sum + b.height, 0) + 64 + key.length * 24
  const canvas = document.createElement('canvas')
  canvas.width = width * 2
  canvas.height = height * 2
  const pen = canvas.getContext('2d')
  pen.scale(2, 2)
  pen.fillStyle = '#FBFAF6'
  pen.fillRect(0, 0, width, height)
  pen.fillStyle = '#332E28'
  pen.font = '600 17px "Segoe UI", Roboto, Arial, sans-serif'
  pen.fillText(title, 16, 30)
  let top = 48
  for (const [i, svg] of charts.entries()) {
    const copy = svg.cloneNode(true)
    copy.setAttribute('width', boxes[i].width)
    copy.setAttribute('height', boxes[i].height)
    copy.style.fontFamily = '"Segoe UI", Roboto, Arial, sans-serif'
    const image = new Image()
    image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(new XMLSerializer().serializeToString(copy))}`
    await image.decode()
    pen.drawImage(image, 16, top, boxes[i].width, boxes[i].height)
    top += boxes[i].height
  }
  pen.font = '15px "Segoe UI", Roboto, Arial, sans-serif'
  for (const { color, text } of key) {
    pen.fillStyle = color
    pen.fillRect(16, top, 16, 16)
    pen.fillStyle = '#332E28'
    pen.fillText(text, 40, top + 13)
    top += 24
  }
  canvas.toBlob((blob) => save(name, blob))
}
