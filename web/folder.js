// Public S3 folders: which image files are in there. tests/web/answers.json has the right answers.

import {uploadAddress} from "./find.js";

export const EXAMPLE = "http://st-vvhr-opendata.s3-website.us-west-2.amazonaws.com/#prefix=disasters%2FFlood%20in%20Nepal%20(Disasters%20Charter%20Activation%201052)%2C%202026%2F";
const MAX_PAGES = 20;
const SPACE_EYE = {provider: "SI Imaging Services", platform: "satellite", license: "CC-BY-4.0", sensor: "SpaceEye-T"};
const quote = text => encodeURIComponent(text).replace(/[!'()*]/g, c => "%" + c.charCodeAt(0).toString(16).toUpperCase());

/** {bucket, region, prefix} from the address of a bucket's own web page, or null. */
export function readLink(link) {
  let url;
  try { url = new URL(link.trim()); } catch { return null; }
  const m = url.host.match(/^([^./]+)\.s3-website[.-]([a-z0-9-]+)\.amazonaws\.com$/i);
  if (!m || url.pathname !== "/" || url.search || !/^https?:$/.test(url.protocol)) return null;
  const prefix = url.hash.startsWith("#prefix=") ? url.hash.slice(8) : "";
  try { return {bucket: m[1], region: m[2], prefix: decodeURIComponent(prefix)}; } catch { return {bucket: m[1], region: m[2], prefix}; }
}

export const fileUrl = ({bucket, region}, key) => `https://${bucket}.s3.${region}.amazonaws.com/${key.split("/").map(quote).join("/")}`;

const plain = xml => xml.replace(/&(?:#x([\da-f]+)|#(\d+)|(lt|gt|quot|apos|amp));/gi, (_, hex, number, name) => name ? {lt: "<", gt: ">", quot: '"', apos: "'", amp: "&"}[name.toLowerCase()] : String.fromCodePoint(parseInt(hex ?? number, hex ? 16 : 10)));
const tag = (xml, name) => plain(xml.match(new RegExp(`<${name}>([^<]*)</${name}>`))?.[1] ?? "");

/** All files under the folder. more: there are so many that the list stops early. */
export async function listFiles({bucket, region, prefix}, getText) {
  const files = [];
  let next = "";
  for (let page = 1; page <= MAX_PAGES; page++) {
    const xml = await getText(`https://${bucket}.s3.${region}.amazonaws.com/?list-type=2&prefix=${quote(prefix)}${next && `&continuation-token=${quote(next)}`}`);
    if (!xml.includes("<ListBucketResult")) throw new Error("This folder gave an answer that this page doesn’t understand.");
    for (const [part] of xml.matchAll(/<Contents>.*?<\/Contents>/gs)) {
      const key = tag(part, "Key"), size = tag(part, "Size");
      if (key) files.push({key, size: size ? Number(size) : null, changed: tag(part, "LastModified")});
    }
    next = tag(xml, "IsTruncated").toLowerCase() === "true" ? tag(xml, "NextContinuationToken") : "";
    if (!next) return {files, more: false};
  }
  return {files, more: true};
}

export const imageFiles = (files, helpers = false) => files.filter(({key}) => /\.tiff?$/i.test(key) && (helpers || !/\/(MASKS|LINEAGE)\//i.test(key)));
export const zipFiles = files => files.filter(({key}) => /\.zip$/i.test(key));

/** ZIP files whose image has been found and checked. The list of a folder can't see inside a ZIP. */
const INSIDE = {"disasters/Flood in Nepal (Disasters Charter Activation 1052), 2026/1st/ST1_20260830_043751_SEN_SSI1_001.zip": "ST1_20260830_043751_SEN_SSI1_001/IMG_01_ST1_PMS/IMG_ST1_202608300437518_PMS_SEN_LWO_202608_03698_001.TIF"};

/** The path that QGIS and GDAL use to look into a ZIP file without downloading it. */
export const zipPath = (url, key) => `/vsizip//vsicurl/${url}${INSIDE[key] ? "/" + INSIDE[key] : ""}`;

/** The upload form. Only SpaceEye-T's own bucket gets its provider and license. Other buckets don't say theirs. */
export function uploadLink(folder, key, page) {
  const known = folder.bucket === "st-vvhr-opendata", name = key.split("/").pop();
  return uploadAddress({title: known ? `SpaceEye-T ${name}` : name, source_url: fileUrl(folder, key), ...(known ? SPACE_EYE : {}), external_id: known ? `spaceeye-t:${key}` : `${folder.bucket}:${key}`, external_url: page});
}
export const facts = folder => folder.bucket === "st-vvhr-opendata" ? `${SPACE_EYE.provider}, ${SPACE_EYE.sensor}, ${SPACE_EYE.license}` : "";
