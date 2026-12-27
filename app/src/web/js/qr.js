// QR kodu üretir (ISO/IEC 18004, bayt kipi, M düzeyi, sürüm 1-10). Dışarıya istek gitmez; kod tarayıcıda çizilir.

// Sürüm başına: [hata düzeltme baytı, 1. grup blok sayısı, bloktaki veri baytı, 2. grup blok sayısı (bir bayt fazla)]
const QR_BLOCKS = [[10, 1, 16, 0], [16, 1, 28, 0], [26, 1, 44, 0], [18, 2, 32, 0], [24, 2, 43, 0], [16, 4, 27, 0], [18, 4, 31, 0], [22, 2, 38, 2], [22, 3, 36, 2], [26, 4, 43, 1]];
const QR_ALIGN = [[], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34], [6, 22, 38], [6, 24, 42], [6, 26, 46], [6, 28, 50]];
const QR_MASKS = [(r, c) => (r + c) % 2 === 0, (r) => r % 2 === 0, (r, c) => c % 3 === 0, (r, c) => (r + c) % 3 === 0,
  (r, c) => (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0, (r, c) => (r * c) % 2 + (r * c) % 3 === 0,
  (r, c) => ((r * c) % 2 + (r * c) % 3) % 2 === 0, (r, c) => ((r + c) % 2 + (r * c) % 3) % 2 === 0];

function qrMultiply(a, b) {
  let product = 0;
  for (let bit = 7; bit >= 0; bit -= 1) {
    product = (product << 1) ^ ((product >> 7) * 0x11d);
    if ((b >> bit) & 1) product ^= a;
  }
  return product & 255;
}

// Reed-Solomon: verinin, `count` dereceli üretici çokterime bölümünden kalan.
function qrErrorBytes(data, count) {
  let generator = [1];
  for (let i = 0, root = 1; i < count; i += 1, root = qrMultiply(root, 2)) {
    const next = [...generator, 0];
    generator.forEach((value, index) => { next[index + 1] ^= qrMultiply(value, root); });
    generator = next;
  }
  const rest = [...data, ...Array(count).fill(0)];
  data.forEach((_, i) => {
    const lead = rest[i];
    if (lead) generator.forEach((value, index) => { rest[i + index] ^= qrMultiply(value, lead); });
  });
  return rest.slice(data.length);
}

function qrCodewords(bytes, version) {
  const [ecCount, first, size, second] = QR_BLOCKS[version - 1];
  const capacity = first * size + second * (size + 1);
  const bits = [];
  const push = (value, length) => { for (let i = length - 1; i >= 0; i -= 1) bits.push((value >> i) & 1); };
  push(4, 4);
  push(bytes.length, version < 10 ? 8 : 16);
  bytes.forEach((value) => push(value, 8));
  push(0, Math.min(4, capacity * 8 - bits.length));
  push(0, (8 - (bits.length % 8)) % 8);
  const data = [];
  for (let i = 0; i < bits.length; i += 8) data.push(parseInt(bits.slice(i, i + 8).join(""), 2));
  for (let pad = 0xec; data.length < capacity; pad ^= 0xec ^ 0x11) data.push(pad);
  const blocks = [];
  for (let i = 0, at = 0; i < first + second; i += 1) {
    const length = size + (i < first ? 0 : 1);
    blocks.push(data.slice(at, at + length));
    at += length;
  }
  const errors = blocks.map((block) => qrErrorBytes(block, ecCount));
  const mixed = (rows, length) => Array.from({ length }, (_, i) => rows.map((row) => row[i])).flat().filter((value) => value !== undefined);
  return [...mixed(blocks, size + 1), ...mixed(errors, ecCount)];
}

// Metnin QR karesi: satır satır, dolu göz true.
function qrMatrix(text) {
  const bytes = [...new TextEncoder().encode(text)];
  const version = 1 + QR_BLOCKS.findIndex(([, first, size, second], i) => first * size + second * (size + 1) >= bytes.length + (i < 9 ? 2 : 3));
  if (!version) throw new Error("Bağlantı QR koduna sığmıyor.");
  const size = 17 + version * 4;
  const grid = Array.from({ length: size }, () => Array(size).fill(false));
  const fixed = Array.from({ length: size }, () => Array(size).fill(false));
  const set = (r, c, dark) => {
    if (r < 0 || c < 0 || r >= size || c >= size) return;
    grid[r][c] = Boolean(dark);
    fixed[r][c] = true;
  };
  for (let i = 0; i < size; i += 1) { set(6, i, i % 2 === 0); set(i, 6, i % 2 === 0); }
  [[3, 3], [3, size - 4], [size - 4, 3]].forEach(([r, c]) => {
    for (let y = -4; y <= 4; y += 1) for (let x = -4; x <= 4; x += 1) {
      const ring = Math.max(Math.abs(x), Math.abs(y));
      set(r + y, c + x, ring !== 2 && ring !== 4);
    }
  });
  const spots = QR_ALIGN[version - 1];
  spots.forEach((r) => spots.forEach((c) => {
    const corner = (r === 6 && c === 6) || (r === 6 && c === size - 7) || (r === size - 7 && c === 6);
    if (corner) return;
    for (let y = -2; y <= 2; y += 1) for (let x = -2; x <= 2; x += 1) set(r + y, c + x, Math.max(Math.abs(x), Math.abs(y)) !== 1);
  }));
  const remainder = (value, divisor, length) => {
    let rest = value;
    for (let i = 0; i < length; i += 1) rest = (rest << 1) ^ ((rest >> (length - 1)) * divisor);
    return (value << length) | rest;
  };
  if (version >= 7) {
    const info = remainder(version, 0x1f25, 12);
    for (let i = 0; i < 18; i += 1) {
      const a = size - 11 + (i % 3), b = Math.floor(i / 3);
      set(b, a, (info >> i) & 1);
      set(a, b, (info >> i) & 1);
    }
  }
  const format = (mask) => {
    const info = remainder(mask, 0x537, 10) ^ 0x5412;  // M düzeyinin iki biti 00'dır
    const bit = (i) => (info >> i) & 1;
    for (let i = 0; i < 6; i += 1) set(i, 8, bit(i));
    set(7, 8, bit(6));
    set(8, 8, bit(7));
    set(8, 7, bit(8));
    for (let i = 9; i < 15; i += 1) set(8, 14 - i, bit(i));
    for (let i = 0; i < 8; i += 1) set(8, size - 1 - i, bit(i));
    for (let i = 8; i < 15; i += 1) set(size - 15 + i, 8, bit(i));
    set(size - 8, 8, 1);
  };
  format(0);
  const words = qrCodewords(bytes, version);
  let index = 0;
  for (let right = size - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5;
    for (let step = 0; step < size; step += 1) for (let side = 0; side < 2; side += 1) {
      const c = right - side, r = (right + 1) & 2 ? step : size - 1 - step;
      if (fixed[r][c]) continue;
      grid[r][c] = Boolean((words[index >> 3] >> (7 - (index & 7))) & 1);
      index += 1;
    }
  }
  const flip = (mask) => grid.forEach((row, r) => row.forEach((_, c) => { if (!fixed[r][c] && QR_MASKS[mask](r, c)) row[c] = !row[c]; }));
  let best = 0, lowest = Infinity;
  for (let mask = 0; mask < 8; mask += 1) {
    flip(mask);
    format(mask);
    const penalty = qrPenalty(grid);
    if (penalty < lowest) [best, lowest] = [mask, penalty];
    flip(mask);
  }
  flip(best);
  format(best);
  return grid;
}

// Okuyucuyu zorlayan desenlerin puanı; en düşük puanlı maske seçilir.
function qrPenalty(grid) {
  const size = grid.length;
  let penalty = 0, dark = 0;
  const lines = [...grid, ...grid.map((_, c) => grid.map((row) => row[c]))];
  lines.forEach((line) => {
    const text = line.map(Number).join("");
    (text.match(/0{5,}|1{5,}/g) || []).forEach((run) => { penalty += run.length - 2; });
    for (let i = 0; i + 11 <= size; i += 1) if (["10111010000", "00001011101"].includes(text.slice(i, i + 11))) penalty += 40;
  });
  for (let r = 0; r < size; r += 1) for (let c = 0; c < size; c += 1) {
    dark += grid[r][c];
    if (r && c && grid[r][c] === grid[r - 1][c] && grid[r][c] === grid[r][c - 1] && grid[r][c] === grid[r - 1][c - 1]) penalty += 3;
  }
  return penalty + Math.floor(Math.abs(dark * 20 - size * size * 10) / (size * size)) * 10;
}

function drawQr(svg, text) {
  const grid = qrMatrix(text);
  svg.setAttribute("viewBox", `-4 -4 ${grid.length + 8} ${grid.length + 8}`);
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", grid.flatMap((row, r) => row.map((dark, c) => (dark ? `M${c} ${r}h1v1h-1z` : ""))).join(""));
  svg.replaceChildren(path);
}
