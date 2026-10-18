// Package the image-model outputs as PDF pages; no diagram rendering or editing.
// Usage: node package_generated_images.cjs <repository-root> <pdf-lib-directory>
const fs = require('node:fs/promises');
const path = require('node:path');

async function main() {
  const [root, pdfLibDirectory] = process.argv.slice(2);
  if (!root || !pdfLibDirectory) throw new Error('Specify repository root and pdf-lib directory.');
  const { PDFDocument } = require(pdfLibDirectory);
  const directory = path.join(root, 'docs', 'images', 'agent-workflow-20261018');
  const filenames = [
    '01-workflow-comparison.png',
    '02-exp001-failure-map.png',
    '03-exp001-failure-cases.png',
    '04-exp001-tools.png',
    '05-graph-embedding-tools.png',
    '06-exp004-tools.png',
    '07-exp004-search-read-status.png',
    '08-exp004-edit-verify.png',
  ];
  const pdf = await PDFDocument.create();
  pdf.setTitle('Gemma exp001 and exp004: agent workflow and exp001 failure analysis');
  pdf.setSubject('Eight infographics created with built-in image_gen: workflow, failure analysis, and tool inputs, outputs, limits, and skill operations.');
  pdf.setCreator('Codex: image_gen outputs packaged with pdf-lib');
  for (const filename of filenames) {
    const image = await pdf.embedPng(await fs.readFile(path.join(directory, filename)));
    const width = 1080;
    const height = width * image.height / image.width;
    pdf.addPage([width, height]).drawImage(image, { x: 0, y: 0, width, height });
  }
  const output = path.join(directory, 'exp001-exp004-agent-workflow.pdf');
  await fs.writeFile(output, await pdf.save());
  const checked = await PDFDocument.load(await fs.readFile(output));
  if (checked.getPageCount() !== filenames.length) throw new Error('Unexpected PDF page count.');
  console.log(JSON.stringify({ output, pages: checked.getPageCount(), sourceImages: filenames }));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
