// Small, dependency-free exports for editable Word documents and PDFs.
const encoder = new TextEncoder();
const xml = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const crc32 = bytes => {
  let crc = 0xffffffff;
  for (const byte of bytes) {
    crc ^= byte;
    for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1));
  }
  return (crc ^ 0xffffffff) >>> 0;
};
function zip(files) {
  const chunks = [], directory = []; let offset = 0, directorySize = 0;
  const header = (size, fields) => {
    const bytes = new Uint8Array(size), view = new DataView(bytes.buffer);
    fields.forEach(([at, value, length]) => length === 4 ? view.setUint32(at, value, true) : view.setUint16(at, value, true));
    return bytes;
  };
  for (const [name, content] of Object.entries(files)) {
    const filename = encoder.encode(name), data = encoder.encode(content), crc = crc32(data);
    const local = header(30, [[0,0x04034b50,4],[4,20,2],[14,crc,4],[18,data.length,4],[22,data.length,4],[26,filename.length,2]]);
    const central = header(46, [[0,0x02014b50,4],[4,20,2],[6,20,2],[16,crc,4],[20,data.length,4],[24,data.length,4],[28,filename.length,2],[42,offset,4]]);
    chunks.push(local, filename, data); directory.push(central, filename);
    offset += local.length + filename.length + data.length;
    directorySize += central.length + filename.length;
  }
  const end = header(22, [[0,0x06054b50,4],[8,Object.keys(files).length,2],[10,Object.keys(files).length,2],[12,directorySize,4],[16,offset,4]]);
  return new Blob([...chunks, ...directory, end], {type:'application/vnd.openxmlformats-officedocument.wordprocessingml.document'});
}
function wordDocument(title, body) {
  const paragraphs = [title, ...body.split(/\r?\n/)].map(line => '<w:p><w:r><w:t xml:space="preserve">' + xml(line) + '</w:t></w:r></w:p>').join('');
  return zip({
    '[Content_Types].xml':'<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
    '_rels/.rels':'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
    'word/document.xml':'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' + paragraphs + '<w:sectPr/></w:body></w:document>'
  });
}
async function pdfDocument(title, body) {
  const canvas = document.createElement('canvas');
  canvas.width = 1190; canvas.height = 1684;
  const ctx = canvas.getContext('2d');
  ctx.font = '24px sans-serif';
  const lines = [];
  for (const paragraph of (title + '\n\n' + body).split(/\r?\n/)) {
    let line = '';
    for (const word of paragraph.split(/\s+/)) {
      const next = line ? line + ' ' + word : word;
      if (line && ctx.measureText(next).width > 994) { lines.push(line); line = word; }
      else line = next;
      while (ctx.measureText(line).width > 994 && line.length > 1) {
        let cut = line.length - 1;
        while (cut > 1 && ctx.measureText(line.slice(0,cut)).width > 994) cut--;
        lines.push(line.slice(0,cut)); line = line.slice(cut);
      }
    }
    lines.push(line);
  }
  const images = [];
  for (let i=0;i<lines.length;i+=48) {
    ctx.fillStyle = 'white'; ctx.fillRect(0,0,1190,1684);
    ctx.fillStyle = '#19234f'; ctx.font = '24px sans-serif';
    lines.slice(i,i+48).forEach((line,j) => ctx.fillText(line,98,125+j*30));
    const blob = await new Promise(resolve => canvas.toBlob(resolve,'image/jpeg',.94));
    if (!blob) throw new Error('Could not prepare PDF page.');
    images.push(new Uint8Array(await blob.arrayBuffer()));
  }
  const chunks = [], offsets = [0]; let length = 0;
  const append = value => { const bytes = typeof value === 'string' ? encoder.encode(value) : value; chunks.push(bytes); length += bytes.length; };
  const object = (id, value) => { offsets[id] = length; append(id + ' 0 obj\n'); append(value); append('\nendobj\n'); };
  append('%PDF-1.4\n');
  object(1,'<< /Type /Catalog /Pages 2 0 R >>');
  object(2,'<< /Type /Pages /Count ' + images.length + ' /Kids [' + images.map((_,i) => (3+i*3) + ' 0 R').join(' ') + '] >>');
  images.forEach((image,i) => {
    const page=3+i*3, picture=page+1, content=page+2;
    object(page,'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /XObject << /Im0 ' + picture + ' 0 R >> >> /Contents ' + content + ' 0 R >>');
    offsets[picture] = length; append(picture + ' 0 obj\n<< /Type /XObject /Subtype /Image /Width 1190 /Height 1684 /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ' + image.length + ' >>\nstream\n');
    append(image); append('\nendstream\nendobj\n');
    const commands = 'q 595 0 0 842 0 0 cm /Im0 Do Q';
    object(content,'<< /Length ' + commands.length + ' >>\nstream\n' + commands + '\nendstream');
  });
  const xref = length;
  append('xref\n0 ' + offsets.length + '\n0000000000 65535 f \n');
  for (let i=1;i<offsets.length;i++) append(String(offsets[i]).padStart(10,'0') + ' 00000 n \n');
  append('trailer\n<< /Size ' + offsets.length + ' /Root 1 0 R >>\nstartxref\n' + xref + '\n%%EOF');
  return new Blob(chunks,{type:'application/pdf'});
}
export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob), a = document.createElement('a');
  a.href = url; a.download = filename; a.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 30000);
}
export async function downloadTranscript(title, body, format) {
  const name = 'learnmate-session-transcript';
  downloadBlob(format === 'docx' ? wordDocument(title, body) : await pdfDocument(title, body), name + '.' + format);
}

