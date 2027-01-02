# Hanzi Worksheet Generator

A local browser-based printable worksheet generator. It uses the open-source `hanzi-writer-data` stroke dataset and creates cumulative stroke practice: the first cell shows stroke 1, the next shows strokes 1–2, then 1–3, and so on, followed by a light full-character tracing cell and blank grid cells.

## Requirements
- Node.js 18 or newer
- npm

## First-time setup

1. Unzip the folder.
2. Open Terminal in the `hanzi-worksheet-generator` folder.
3. Run:

   ```bash
   npm install
   ```

4. Start the local app:

   ```bash
   npm run dev
   ```

5. Open the local address printed by Vite (normally `http://127.0.0.1:5173`).

The first setup downloads the app dependencies and the stroke dataset. `npm run dev` copies the data into the local app. After setup, worksheet generation does not need an internet connection.

## Use
- Paste Chinese text (HSK lists, sentences, or a custom character list).
- Choose Tian grid, Mi grid, or plain squares.
- Choose blank practice cells and cell size.
- Click **Generate worksheet**.
- Click **Print / Save PDF** and choose “Save as PDF”. Set paper to A4 and scale to 100%.

## Notes
- Duplicate characters are removed automatically while preserving first appearance.
- The worksheet is unlimited in character count; very large lists can create large PDFs and take longer to render.
- Each character is kept as a practice block, but a character with many strokes may wrap across the page width.
- The stroke dataset is provided by the `hanzi-writer-data` package. This project is an independent worksheet interface and is not affiliated with Hanzi Writer.
