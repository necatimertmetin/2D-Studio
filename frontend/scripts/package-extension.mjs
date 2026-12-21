import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { deflateRawSync } from "node:zlib";

const root = fileURLToPath(new URL("../../", import.meta.url));
const source = join(root, "chrome-extension");
const output = join(root, "frontend", "public", "downloads");
const files = ["manifest.json", "background.js", "content.js", "studio-radio.js", "audio.html", "audio.js",
  "popup.html", "popup.css", "popup.js", "2d-avatar.webp", "README.md",
  ...[16, 32, 48, 128].map(size => "icon-" + size + ".png")];

function crc32(data) {
  let crc = 0xffffffff;
  for (const byte of data) {
    crc ^= byte;
    for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

const entries = [], directory = [];
let offset = 0;
for (const file of files) {
  const name = Buffer.from("2D/" + file);
  const data = readFileSync(join(source, file)), compressed = deflateRawSync(data);
  const crc = crc32(data);
  const local = Buffer.alloc(30);
  local.writeUInt32LE(0x04034b50, 0); local.writeUInt16LE(20, 4);
  local.writeUInt16LE(8, 8); local.writeUInt16LE(33, 12);
  local.writeUInt32LE(crc, 14); local.writeUInt32LE(compressed.length, 18);
  local.writeUInt32LE(data.length, 22); local.writeUInt16LE(name.length, 26);
  const central = Buffer.alloc(46);
  central.writeUInt32LE(0x02014b50, 0); central.writeUInt16LE(20, 4); central.writeUInt16LE(20, 6);
  central.writeUInt16LE(8, 10); central.writeUInt16LE(33, 14);
  central.writeUInt32LE(crc, 16); central.writeUInt32LE(compressed.length, 20);
  central.writeUInt32LE(data.length, 24); central.writeUInt16LE(name.length, 28);
  central.writeUInt32LE(offset, 42);
  entries.push(local, name, compressed); directory.push(central, name);
  offset += local.length + name.length + compressed.length;
}
const central = Buffer.concat(directory), end = Buffer.alloc(22);
end.writeUInt32LE(0x06054b50, 0); end.writeUInt16LE(files.length, 8);
end.writeUInt16LE(files.length, 10); end.writeUInt32LE(central.length, 12); end.writeUInt32LE(offset, 16);
mkdirSync(output, { recursive: true });
writeFileSync(join(output, "2D-chrome.zip"), Buffer.concat([...entries, central, end]));
