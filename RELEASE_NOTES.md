# Release Notes

User-facing highlights for each Wafer release. These notes are shown in the Update panel and used as the GitHub Release body.

## [v0.10.0]

### Highlights
- Databases are about 4x smaller and most searches are faster; each converts once on first open, showing "Updating database…" until done.
- New layouts: Bento and Spiral.
- Floating panels in Edit Mode can be minimized and maximized.

### Improvements
- Filter key lists show every key of the database, with counts for the selected folders.
- Standard mouse preset: Right+Left toggles selection, Right+X1/X2 select the folder / scroll to the file, Shift+Right opens the Windows shell menu.

### Fixes
- Fixes for layouts, Folder Manager, floating panels, window restore, bindings and the grid tile size.

### Notes
- The grid tile size resets once after updating.

## [v0.9.0]

### Highlights
- Notices pop up on the panel you are working in, in any window.
- Grid View → Keep Position keeps the center item (by index or path) or the selection in place when the grid relayouts.

### Improvements
- An idle Viewer uses far less CPU, and searches return quickly while indexing.
- The progress bar counts files as done/total from the scan to the end of collection.
- Auto search after file updates and after metadata updates can be turned off separately.
- Duplicate also marks files that share both content and file name.

### Fixes
- Fixes for Full Hash, database names, the video viewer, Batch Renamer, Plugin Manager and Key Filter.

## [v0.8.5]

### Highlights
- Folder Manager: Auto Select FolderTree selects the same folders in the window's FolderTree as you select them.

### Improvements
- Florence captions, duplicate checks and Mapping process files in batches and finish sooner.

### Fixes
- Files another program is using are collected again later instead of failing; a file that keeps failing waits until ReScan All or Restart All.
- A model that fails to load is retried after a few minutes instead of failing every file until a restart.
- Paste and move no longer let the indexer pick up unfinished copies, and wait for a file another program holds.
- Batch Renamer highlights selected rows in the accent colour.

## [v0.8.4]

### Highlights
- Folder Manager (Setting → Folder Manager): a folder tree with file and folder counts, and rules that mark folders by count and search query.
- Right-click a folder → Files in Folder to cut or copy every file in it or below it.

### Improvements
- Mapping, folder searches and the Regex filter are faster on large libraries, and Regex now matches the full pattern.

### Fixes
- Paste, drop, move and rename no longer lose files: conflicts are asked as they happen, overwrites keep the original until done, and Delete always uses the Recycle Bin.
- Indexing is more reliable: no files lost under junctions or unreadable folders, no endless retries, and faster stops.
- Many fixes for key and mouse bindings, Batch Renamer, presets, Plugin Manager, the WebUI and the folder tree.
- The progress bar is green like the WebUI's and no longer stays full after a short job.

## [v0.8.3]

### Fixes
- Indexing a database no longer stops until a restart after its message queue was locked for a few seconds.
- Starting indexing no longer logs a "database is locked" error.

## [v0.8.2]

### Highlights
- WebUI viewer: swipe between images, and the controls fade when idle (tap the image to show them, or turn off "auto hide UI").

### Improvements
- Setting → Cache Limits sets how much memory images and the database use; Animated, Zip, Mapping and WebUI caches have their own limits.
- Images already seen in the Viewer show in the grid and panels without reloading, and background processes start faster with less memory.
- WebUI: pull down on the grid to refresh, and it reopens with the Viewer when it was open last time.

### Fixes
- Full-size JPEGs now follow their EXIF rotation.
- Indexing no longer crashes or leaves files uncollected, and Restart Tray / Restart All from the Tray work again.

## [v0.8.1]

### Improvements
- Searching inside a folder and listing keys are much faster on large databases.
- Databases are smaller and save collected data faster.
- WebUI Settings adds Allowed hosts, so you can reach the WebUI by your own domain names.

### Fixes
- Folder searches on a drive or network share root now find its files.
- Regex search on the file hash key now matches file hashes.
- Security: the network WebUI blocks DNS rebinding, videos open only local files, and 7zr.exe is verified before use.

## [v0.8.0]

### Highlights
- Each workspace opens in its own window; Open Viewer lets you pick one or start a new one.
- Optional Explorer "Open with Wafer" menu opens a file in the workspace you choose.

### Improvements
- File menu adds Open File With (send files to a program) and Show From Path.
- WD14 can use other tagger models and outputs copyright, artist and meta tags.
- Menus are reorganized, and the Mapping panel pans more smoothly.

### Fixes
- Edited, moved or deleted files refresh in the grid and viewer, and safe saves or chained renames no longer lose files.

## [v0.7.10]

### Highlights
- New Mapping panel places files on a 2D map by similar tags, metadata or colors, and groups them.

### Improvements
- WebUI adapts to smartphone screens and loads pages and metadata faster.
- WebUI adds a "direct-child files only" setting, and search matches keywords with OR by default.
- Search can keep spaces around keywords via a new "Trim spaces" option.
- NovelAI V4 character prompts are now searchable.

### Fixes
- Tags and collection results are no longer lost when a file changes or moves mid-collection.
- Password-protected ZIP entries are skipped, and the Explorer right-click menu no longer leaks.

## [v0.7.9]

### Improvements
- Database Manager can now edit existing source, ignore folder, and ignore pattern entries, and supports ignore patterns (e.g. *cache*) alongside ignore folders.
- WebUI metadata panel shows file and source details plus which extensions have collected data for the selected item.
- WebUI shows a slim loading bar instead of a spinner while searching.

### Fixes
- Reduced leftover exiftool.exe processes left running in the background, including a rare crash during shutdown.
- Ignore folders and patterns set before startup are now applied immediately to live file watching, not just full scans.
- Other extensions using external tools (7-Zip, ffprobe, plugin installs) no longer leave orphaned processes behind.

## [v0.7.8]

### Highlights
- WebUI search now runs live as you type, with AND/OR matching and a configurable separator.
- WebUI grid supports auto-scroll with adjustable speed.

### Improvements
- WebUI key catalog and metadata are now grouped by source.
- WebUI search filter popup now opens instantly instead of showing a loading state.
- WebUI folder tree only shows an expand arrow where there's something to expand.
- WebUI thumbnails match the size of their grid cell for sharper images.

## [v0.7.7]

### Highlights
- Wafer can now be accessed from a browser through a new WebUI.
- A new Duplicate extension tags files that share identical content.

### Improvements
- WebUI can run headless and be restricted to local access or shared on your network.
- Database Manager and Batch Renamer can now be opened as standalone windows.

### Fixes
- The WebUI reconnects and recovers viewer navigation after a lost connection, showing a status banner.
- Dropping malformed clipboard data no longer crashes the app.

## [v0.7.6]

### Highlights
- Batch Rename now shows original files and renamed results in separate synchronized previews.

### Improvements
- Batch Rename previews can be rearranged, resized, and tuned for thumbnail quality, fit, and scrolling.
- Use middle-drag to reorder files and sort any Batch Rename column from its context menu.
- Standalone tools can now be minimized and maximized.

### Fixes
- Video playback releases its video output while its window is minimized.

## [v0.7.5]

### Highlights
- Text Generation now reads generation metadata from NovelAI, Stable Diffusion WebUI/Forge, and ComfyUI files.
- ComfyUI workflows can be viewed and dragged into ComfyUI.
- Metadata Filter lets you keep or exclude selected metadata fields for each provider.

### Improvements
- Recollect commands can refresh selected files, folders, or databases with optional data deletion.
- Database Manager can independently delete and recollect collector or parser data.
- Plugin Manager remembers active extensions, opens when setup is needed, and offers a restart action.

### Fixes
- Removing filtered metadata and plugin data now keeps displayed results in sync.

## [v0.7.4]

### Highlights
- Portable builds can now download updates in the Update panel, follow progress, and apply them after restart.
- Portable builds now include an uninstaller that removes the app and can also remove your data.

### Improvements
- A new Quit All command closes every Viewer and the Tray together.
- Restored windows and popups that would open off-screen are now moved back into view.
- AutoScroll can now loop back to the top and optionally rerun the current query.

### Fixes
- Quit, restart, and update installs now close leftover windows and background processes more reliably.

## [v0.7.3]

### Highlights
- Image Spread now has its own toggle and can keep visible pages the same size for easier multi-page viewing.
- Panel menus now include quick actions to reset the whole layout or floating panel positions.

### Improvements
- Normal navigation now moves file-by-file while slideshow advances by the visible spread.
- Grid refreshes keep your scroll position by default; an option can scroll to the selected item instead.

### Fixes
- Renamed files in watched folders recover in the database more reliably.
- Restarting with a panel isolated no longer leaves the layout collapsed.
- Deleting a metadata key now asks for confirmation.

## [v0.7.2]

### Improvements
- Viewer windows keep the correct Windows taskbar identity for consistent grouping and relaunch.
- Portable packages no longer include test-only files.

### Fixes
- Idle rescans recover missed folder changes more reliably.

## [v0.7.1]

### Highlights
- Metadata sections now share a searchable card layout with a unified edit dialog.
- EXIF and media metadata are now editable like other metadata cards.

### Fixes
- Long-running metadata indexing is interrupted less often.

## [v0.7.0]

### Highlights
- Dependency downloads are safer and more reliable.
- Pending extension installs finish more cleanly at startup.

### Fixes
- File actions now reject archive members and other non-physical paths.
- Video hover playback cleans up more safely.

## [v0.6.19]

### Highlights
- Added an Update panel to check the latest release, read notes in-app, and open the download page.
- Wafer can check for updates on startup, with options to skip or remind later.

### Improvements
- Batch Rename opens in natural name order, starts editing with Enter or F2, and adds separate fit controls for the left and right previews.

## [v0.6.18]

### Highlights
- Added a built-in multi-page image viewer with configurable spreads and reading direction.
- Archive members and other virtual files render more consistently.
- Batch rename editing stays steadier while you work.
- Plugin enable/disable choices are saved more reliably across restarts.

### Fixes
- If one renderer can't open a file, Wafer now tries the next one instead of stopping.