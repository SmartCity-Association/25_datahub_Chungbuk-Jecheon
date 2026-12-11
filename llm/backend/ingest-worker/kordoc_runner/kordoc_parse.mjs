import { readFile } from "node:fs/promises";
import { extname } from "node:path";

const filePath = process.argv[2];

if (!filePath) {
  process.stderr.write("usage: node kordoc_parse.mjs <file-path>\n");
  process.exit(2);
}

for (const method of ["debug", "error", "info", "log", "warn"]) {
  console[method] = (...args) => {
    process.stderr.write(`${args.map(String).join(" ")}\n`);
  };
}

try {
  // Pause the generic format dispatcher; preserve it for future restoration:
  // const { parse } = await import("kordoc");
  // const result = await parse(filePath, { filePath });
  // Reject before loading Kordoc, including direct runner invocations.
  const ext = extname(filePath).toLowerCase();
  if (ext !== ".pdf" && ext !== ".docx") {
    throw new Error("UNSUPPORTED_FILE_TYPE: only PDF and DOCX parsing are enabled");
  }
  const bytes = await readFile(filePath);
  if (ext === ".pdf" && bytes.subarray(0, 1024).indexOf("%PDF-") === -1) {
    throw new Error("PDF_HEADER_INVALID");
  }
  // DOCX is a ZIP container: it must start with the local file header "PK\x03\x04".
  if (ext === ".docx" && !(bytes[0] === 0x50 && bytes[1] === 0x4b && bytes[2] === 0x03 && bytes[3] === 0x04)) {
    throw new Error("DOCX_HEADER_INVALID");
  }
  const { parsePdf, parseDocx } = await import("kordoc");
  const buffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
  const result = ext === ".docx" ? await parseDocx(buffer, { filePath }) : await parsePdf(buffer, { filePath });
  process.stdout.write(JSON.stringify(sanitizeResult(result)));
} catch (error) {
  const message = error instanceof Error ? error.message : String(error);
  process.stderr.write(message + "\n");
  process.exit(1);
}

function sanitizeResult(result) {
  if (!result || typeof result !== "object") return result;
  return {
    ...result,
    blocks: Array.isArray(result.blocks) ? result.blocks.map(sanitizeBlock) : result.blocks,
    images: Array.isArray(result.images) ? result.images.map(sanitizeImage) : result.images,
  };
}

function sanitizeBlock(block) {
  if (!block || typeof block !== "object") return block;
  const next = { ...block };
  if (next.imageData) {
    next.imageData = sanitizeImage(next.imageData);
  }
  if (Array.isArray(next.children)) {
    next.children = next.children.map(sanitizeBlock);
  }
  return next;
}

function sanitizeImage(image) {
  if (!image || typeof image !== "object") return image;
  const length = image.data?.length ?? image.data?.byteLength ?? 0;
  return {
    filename: image.filename,
    mimeType: image.mimeType,
    byteLength: length,
  };
}
