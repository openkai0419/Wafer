# Color Search

Extracts the main colors of each image (six by default, 1 to 30) and stores them as content-hash tags.

Each palette slot is stored as a packed RGB integer under `color.palette.1`, `color.palette.2`, and so on. The filter UI displays colors as hex swatches and filters by RGB distance tolerance.
