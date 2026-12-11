// Small browser-only PDF receipt for the public demo. It has no fiscal validity.
const PAGE_WIDTH = 227; // 80 mm thermal receipt

function asLatin1(value) {
  return String(value ?? "")
    .replace(/[–—−]/g, "-")
    .replace(/[‘’]/g, "'")
    .replace(/[“”]/g, '"')
    .replace(/[^\x0A\x0D\x20-\xFF]/g, "?");
}

function bytes(value) {
  return Uint8Array.from(asLatin1(value), (character) => character.charCodeAt(0));
}

function wrap(value, limit = 40) {
  const words = asLatin1(value).split(/\s+/);
  const lines = [];
  let line = "";
  for (const word of words) {
    if (line && `${line} ${word}`.length > limit) {
      lines.push(line);
      line = word;
    } else {
      line = line ? `${line} ${word}` : word;
    }
  }
  if (line) lines.push(line);
  return lines;
}

function pdfText(value) {
  return asLatin1(value).replaceAll("\\", "\\\\").replaceAll("(", "\\(").replaceAll(")", "\\)");
}

function money(value) {
  return Number(value || 0).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

export function buildDemoSalePdf(sale) {
  const lines = [];
  const add = (text, bold = false, size = 9) => {
    for (const part of wrap(text)) lines.push({ text: part, bold, size });
  };
  const rule = () => add("----------------------------------------");

  add("PRÉVIA DE CUPOM - SEM VALOR FISCAL", true, 10);
  add(sale.emitente?.nome_fantasia || "ModaFiscal ERP", true);
  add(`CNPJ: ${sale.emitente?.cnpj || ""}`);
  rule();
  add(`Venda: ${String(sale.numero).padStart(6, "0")}  Data: ${sale.created_at}`);
  rule();
  for (const item of sale.items || []) {
    add(item.descricao, true);
    if (item.tamanho || item.cor) add(`${item.tamanho || ""} / ${item.cor || ""}`);
    add(`${item.quantidade} x ${money(item.valor_unitario)} = ${money(item.valor_total)}`);
  }
  rule();
  add(`Subtotal: ${money(sale.subtotal)}`);
  if (Number(sale.desconto)) add(`Descontos: ${money(sale.desconto)}`);
  add(`TOTAL: ${money(sale.total)}`, true, 11);
  rule();
  for (const payment of sale.payments || []) add(`${payment.descricao_pag}: ${money(payment.valor)}`);
  if (Number(sale.troco)) add(`Troco: ${money(sale.troco)}`);
  if (sale.dest_doc) add(`CPF: ${sale.dest_doc}`);
  rule();
  add("Demonstração online. Documento não autorizado pela SEFAZ.");

  const pageHeight = Math.max(420, 35 + lines.reduce((total, line) => total + line.size + 5, 0));
  let y = pageHeight - 22;
  const stream = lines.map(({ text, bold, size }) => {
    const command = `BT /${bold ? "F2" : "F1"} ${size} Tf 12 ${y.toFixed(1)} Td (${pdfText(text)}) Tj ET`;
    y -= size + 5;
    return command;
  }).join("\n");
  const streamBytes = bytes(stream);
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${PAGE_WIDTH} ${pageHeight}] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    `<< /Length ${streamBytes.length} >>\nstream\n${stream}\nendstream`,
  ];
  let output = "%PDF-1.4\n";
  const offsets = [0];
  for (const [index, object] of objects.entries()) {
    offsets.push(bytes(output).length);
    output += `${index + 1} 0 obj\n${object}\nendobj\n`;
  }
  const xrefOffset = bytes(output).length;
  output += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (const offset of offsets.slice(1)) output += `${String(offset).padStart(10, "0")} 00000 n \n`;
  output += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xrefOffset}\n%%EOF\n`;
  return new Blob([bytes(output)], { type: "application/pdf" });
}
