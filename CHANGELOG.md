# Changelog

All notable changes to this project will be documented in this file.

Format based on [Keep a Changelog](https://keepachangelog.com/).

## [v0.10.0]
### Added
- Bento layout: frames of varied sizes, each split into three images fitted to their shape; no straight seam runs across a band.
- Spiral layout: one golden-ratio spiral per page, long side across the grid, deeper at smaller scales.
- Floating panels in Edit Mode have minimize and maximize buttons, and a maximized panel comes back maximized.
- Filter key lists show every key of the database; counts cover only the selected folders and update without rebuilding the list.
- Standard mouse preset: Right+Left toggles grid selection, Right+X2 / Right+X1 scroll the grid to the file / select its folder from any panel, Shift+Right opens the Windows shell menu, and Shift+Left outside the grid opens the file with another program.

### Changed
- Databases store files, keys and hashes as integer ids: about 4x smaller, writes 4-5x faster and most searches faster. Each database is converted once on first open (it resumes if interrupted; until done the Grid View shows "Updating database…" instead of the list).
- Filters build SQL with `build_file_query` / `build_file_condition`; extensions that override `build_path_query` must rename it.
- Filters, sorts, layouts, rename sources and command groups ignore `PRIORITY`: builtins come first, then Plugin Manager's Order, then other extensions.
- The grid tile size is kept relative to the grid width; the saved size resets once.
- Copy and paste write each file under a temporary name and show it only when complete; settings, caches and downloads are written the same way.
- Faster indexing writes, Folder Manager with many subfolders, thumbnail cache cleanup, Tray process lookup, MultiSpan layout and plugin loading.

### Fixed
- Layouts: MultiSpan and Partition no longer shrink when vertical, Justified (Optimized) no longer makes the first rows too tall, MultiSpan puts wide images in 1x1 cells, MultiSpan Tiling images average the scale, and Partition cells are never a few pixels wide.
- Grid tiles no longer grow after opening and closing a panel.
- Folder Manager adds and removes folders created or deleted outside Wafer.
- The Grid View no longer turns white in its own window while a video viewer is open, panels floating when entering Edit Mode no longer stay white, and toggling Edit Mode quickly no longer shows every panel twice.
- Quit All, a Tray crash or an update restart no longer skip the next update check or make Restart All reopen closed windows.
- A file renamed to another file type is collected right away, and pending collection is no longer lost if the indexer stops mid-write.
- Keep both on a folder numbers the whole name ("2024.01.01 (2)").
- Reset to Defaults in the binding editors also drops bindings saved earlier, and a key bound to a closed panel can no longer fire on a new one.
- An extension that needs installing again is warned about once, from the Tray, with the real cause; missing files log one line without a traceback.

## [v0.9.0]
### Added
- Grid View → Keep Position: Center Item (Index) (default), Center Item (Path) or Selection stays in place on relayout, replacing Scroll to selection on update.
- Query menu: Auto Execute on File Update and Auto Execute on Metadata Update replace Auto Execute on Database Update.
- Duplicate marks `duplicate.has_same_name` on a file that shares its hash and file name (case-insensitive) with another.
- The Log panel shows each line's database and names process tabs by database; log file names include the database.
- Parsers can declare `peers` (sources whose results depend on a source) to have them collected again around file changes, and results with `status=None` write data without changing collection status.
- `safe_download` can check redirect hosts and cap the download size.

### Changed
- Notices show as toasts on the panel the user worked in, in any window; in a burst only the last few show, and the rest, and notices for minimized windows, go to the log.
- Auto Execute on Parameter Change is renamed Re-query on Parameter Change.
- Debug logs are recorded only in dev mode and debug profiles, and routine internal steps log at debug.
- The progress bar counts files done/total from scan to the end of collection, and a new Viewer shows the current progress at once.
- A superseded search stops its SQLite query; database updates while indexing no longer cancel the running search but rerun it once afterwards.
- Inference collectors free memory after unloading engines, and Florence empties the CUDA cache.
- IPC loops wake on send and wait long while idle.
- Plugin Manager opens faster (extension cards built in chunks, log font without a font scan) and Save is the default button.

### Fixed
- An idle Viewer no longer burns CPU in a grid repaint loop, holds the GIL while painting (slowing background searches), or keeps a stale progress bar glowing.
- The Grid keeps the view on zoom, resize and requery instead of jumping to the selection, and no longer briefly lists another database's files after a switch.
- Indexing: a stale Full Hash no longer overwrites a newer hash, a malformed plugin result drops only its own message, a `peers` that is not a classmethod no longer stops the indexer, and the progress bar no longer finishes and then counts again.
- The stalled-indexing warning still appears when a background task hangs, and says to use Restart Tray.
- New database names are checked case-insensitively on Windows with the reason shown, and pasted folders are normalized.
- Collector settings apply while a preview runs, and collector requests no longer block IPC.
- Plugin Manager keeps saved overrides when saving before the extension cards are built.
- The video viewer paints black when mpv draws nothing.
- Scroll to GridView says when the file is not in the Grid, and preset, rename and empty-selection results are reported again.
- Key Filter's check-all label follows the search, WebUI infotext keeps unquoted JSON values whole, ffmpeg skips cover-art frame rates, and Batch Renamer ignores leading dots in a custom extension.
- Log cleanup skips files another process removed, and each DLL directory is added once per process.

## [v0.8.5]
### Added
- Folder Manager: Auto Select FolderTree (toolbar button and Viewer command) selects the panel's selected folders in the window's FolderTree; the setting is shared by all windows.
- Plugins can override `process_batch` to handle a whole batch in one call.
- Plugins can call `retry_later` to collect a path again and pause or fail it after N failures; unexpected errors go to `on_error`, which pauses a path after three. ReScan All and Restart All resume paused paths.

### Changed
- Folder Manager's folder menu offers Select FolderTree when the window shows the same database, replacing Show in FolderTree.
- Florence captions four images per generate call, duplicate checks a whole batch with two queries, and Mapping places a whole batch at once on one BLAS thread.

### Fixed
- Files in use by another program are collected again later instead of failing (ExifTool, ffmpeg, full hash, zip), and an ffprobe timeout is retried up to five times.
- A missing engine or tool, a timeout, a database error or a stop no longer marks files as failed; they are collected again.
- Inference collectors keep an engine loaded while it is in use, and a model that failed to load is retried after five minutes or a settings change instead of failing every file until a restart.
- Text generation parsers fail files without a prompt instead of retrying them forever.
- Mapping leaves files unplaced, not failed, when stopping interrupts training.
- Paste and move write to a `.wafer-partial` copy the indexer ignores, and wait for a file another program holds before replacing or removing it.
- Files whose plugin batch is still running are no longer reset and sent again by the idle retry task.
- Batch Renamer fills selected rows with the accent colour.

## [v0.8.4]
### Added
- Folder Manager panel (Setting → Folder Manager, also from the Tray): a folder tree with Files / All files / Folders / All folders counts from disk, its own database picker, and live updates.
- Folder Manager rules: name, color, optional search query and count conditions; matching folders get a badge, and Select matches / Matches only / Collapse all are bindable commands.
- Files in Folder (folder right-click in FolderTree and Folder Manager): cut or copy the direct files or all files below, or only a rule's matches.
- Adding a mark with the name of a deleted mark that left data asks whether to restore or delete that data.

### Changed
- Paste and drop ask about each conflict when the copy reaches it, with overwrite / rename / skip / cancel and separate "apply to all" for existing files, selected items and folders; closing the dialog cancels.
- Folder right-click menus are grouped under the Viewer menu's section headers; the Tray no longer shows the FolderTree menu.
- Preset Apply / Rename / Delete / Overwrite from the menu pick the preset by name, and saving over an existing name asks first.
- Mapping draws all dots in one call and reads only the columns it needs, so large maps draw much faster.
- Folder lookups use an index range, and the key list is no longer rebuilt per text filter row on folder changes.
- The Regex filter tests the real pattern in SQL, so lookarounds, optional groups and inline flags no longer hide matches.
- ZIP archives are indexed in one pass from one open archive, skipping non-image members.
- Restart Tray and Quit All check the Tray lock before scanning every process.

### Fixed
- Overwrites go through a temporary copy, a file never replaces a folder, case-only renames work, Delete always uses the Recycle Bin off the UI thread, and only one paste runs at a time.
- Batch Renamer flags missing files and existing names, asks before overwriting, and reports skipped renames.
- Key and mouse bindings: symbol keys save and work, a drag no longer fires a click, edited bindings apply without a restart, and menus show new shortcuts at once.
- Grid Scroll Up/Down use the fractional multiplier (1.5) instead of rounding it down.
- A partial rescan keeps files outside its folder, unreadable folders keep their files, and junctions are walked without loops or duplicates.
- Indexing: timed-out files are not retried forever, unrun files are retried, a slow worker no longer takes every pending file, moves with a full hash are detected, and the indexer stops faster.
- Database names with `#` or `%` work, an interrupted schema upgrade no longer empties tables, and reading folder settings no longer recreates a deleted database.
- Search: archive members stay in results without subfolders, date filters use local days with both Between ends, and an extension's sort no longer drops the Query menu.
- WebUI: receives indexer events, no longer stalls a database delete, keeps scroll and viewer when a session expires, follows the Viewer's ignore patterns and sort, explains a busy port, and offers TIFF as a download.
- FolderTree reloads off the UI thread, rejects rename names that leave the folder, and keeps its state after a late expand.
- Settings, workspace, plugin settings, install queue and translations are written atomically under a lock; unreadable files are set aside instead of overwritten.
- Plugin Manager keeps collector defaults and plugin order after Save, and Open works in its standalone window.
- Inter-process messaging no longer stalls on one busy process, cleans dead outboxes once from the Tray, and logs dropped messages.
- Extensions: video loop seek, rotated video aspect, sharp animated grid frames, Florence variant and retry, wd14 + Florence installable together, and panels no longer delay thumbnails.
- Layout: floating panels that cannot close stay open, the only docked panel regains its width, Esc-closed standalone windows reopen, and the Content Viewer shrinks below 200 px.
- Theme colors for tooltips, notices and menu headers; image fit padding adds a margin instead of cropping.
- The Viewer's progress bar uses the WebUI's green and no longer stays full and still after a job that ends right after it starts.

## [v0.8.3]
### Fixed
- An Indexer no longer stops sending collection and parsing work until a restart after its message queue stays locked for over 5 seconds.
- An Indexer no longer logs a "database is locked" error when its first collection and parsing work start at once.

## [v0.8.2]
### Added
- WebUI viewer: swipe between images (the neighbor is preloaded); the controls fade after 3 seconds idle when they overlap the image, tapping the image toggles them, and an "auto hide UI" switch in the viewer menu turns the fade off.
- WebUI grid: pull down at the top to re-run the query.
- Setting → Cache Limits (Viewer and Tray) sets the in-memory image cache per Viewer and the SQLite cache per process (512 MiB each; the SQLite limit applies after a restart).
- Own cache limits for animated frames (Widgets → Animated), Zip extraction (Widgets → Zip), Mapping thumbnails (gear popup) and WebUI thumbnails on disk (WebUI Settings).
- The WebUI reopens with the Viewer when it was open last time, and launching it again brings its window to the front.

### Changed
- The Viewer, Grid and panels share one image cache: an image seen in the Viewer shows in the Grid and thumbnails without decoding again, and small images are no longer enlarged in Batch Renamer and Mapping.
- Animated files play the Grid's frames until the full decode is ready, then continue at the same frame.
- Workers and Indexers load only the plugins they run, and numpy, requests and QtWebEngine load only when used, so processes start faster and use less memory.
- A notified worker reads only its sender's outbox, removing a cap of about 20 batches per second; messages of dead senders are dropped after 30 days.
- The database WAL is kept to 64 MB after use.
- NovelAI character captions are separated by a blank line.
- The WebUI settings button shows a gear.

### Fixed
- Full-size JPEGs, and thumbnails made from them, follow their EXIF orientation.
- An Indexer waits for another process's WAL recovery instead of crashing, and a WAL checkpoint no longer breaks writes on other Indexer threads.
- Files no longer stay waiting to be collected when a batch is lost (first wd14 / full_hash collection, or a batch that failed to reach the outbox).
- Restart Tray and Restart All from the Tray bring the Tray back, and Restart All from a Viewer keeps a headless WebUI headless.
- A broken image loader (e.g. cv2) no longer stops the Viewer from starting.

## [v0.8.1]
### Added
- WebUI Settings: Allowed hosts list (+/-) accepts extra domain names (e.g. `*.example.com`) on any bind and shows the names always allowed for the chosen bind; rejected hosts are logged once.
- Filter plugins can return a path condition (`build_path_condition`) so global filters such as folders narrow every other filter.

### Changed
- Folder searches use a path range pushed into every filter: small folders and folder + keyword searches are tens to hundreds of times faster.
- Plain searches read only paths and aspect ratios, and the key list counts per key (about 10x faster).
- The (key, value) indexes on meta_info and tags are dropped on open: databases are about 21% smaller and writes faster.
- Results with equal sort values are ordered by path.
- Pillow 13.0.0 and aiohttp >= 3.14.4 for known vulnerabilities; color palettes sample transparent images as before.
- Release checks run an E2E that updates a copy of the portable build through the real updater, launcher and app.

### Fixed
- Folder searches on a drive or network share root (e.g. `D:/`) found no files.
- Regex search on the file hash key now matches file hashes.
- Network-bound WebUI rejects domain-name Host headers (DNS rebinding) except IPs, dotless names and LAN/Tailscale names, and rejects `Origin: null`.
- Video playback opens only local media (no references, ytdl, scripts or network protocols).
- 7zr.exe comes from a pinned release verified by SHA256, and an unverified copy is replaced.
- Keyword mode accepts only AND/OR, database deletion no longer matches glob characters in its path, and grid tooltips show paths as plain text.

## [v0.8.0]
### Added
- Workspaces open one window each; opening a workspace that is already open brings its window to the front.
- Workspace picker: Open Viewer chooses a workspace or starts a new one, and Recent greys out open workspaces and opens a row on click.
- Explorer "Open with Wafer" menu (Setting → Explorer Menu): opens a file in a chosen workspace and database. The uninstaller removes it.
- File → Open File With sends the selected files to a program set in its options.
- File → Show From Path shows a pasted path in the viewer, optionally selecting its folder and scrolling the grid to it.
- WD14: select a tagger model from `lib/models/` (configured by `tagger.json`), with copyright, artist and meta output; the preview highlights searched tags.

### Changed
- Menus are reorganized into File / Selection / Query / Widgets / Panel / Workspace / Process / Setting.
- Edited, moved or deleted files drop their cached images and reload in the grid and viewer.
- Mapping repaints only what changed on pan and keeps the image nearest the center in front; the toolbar is regrouped and Map's "Group size" is now "Subgroup size".
- Renaming a workspace updates its window title; tray "Quit" is now "Quit Tray".
- Tests isolate AppData so they never touch the real databases.

### Fixed
- A safe save that moves the original aside and recreates it no longer drops the file, and chained renames no longer leave ghost rows.
- A database switch during workspace restore no longer drops the restore and queued opens.
- A new database's indexer is tied to the tray like the others.
- Headless WebUI waits for pending extension installs before loading plugins.

### Removed
- New Window and Restore Workspace Slot commands (replaced by Open Viewer and the workspace picker).

## [v0.7.10]
### Added
- Mapping extension: a panel that places files on a database-wide 2D map by similar tags, metadata, numbers, colors or folders, and groups them; a per-database background parser keeps new files placed.
- Mapping view: Ctrl+A selects all, F frames the selection, and Ctrl+wheel resizes images.
- NovelAI parser joins V4 character captions into `caption/char_captions` for both prompt and negative prompt.
- WebUI: "direct-child files only" setting limits folder results to files directly inside the selected folder.
- Search filter: "Trim spaces" option to keep or strip spaces around separated keywords.
- Parsers can choose trigger keys per database and be loaded but off by default per database.

### Changed
- WebUI layout adapts to narrow screens, stacking the sidebar and metadata panel and enlarging touch inputs.
- WebUI grid rows fill the width evenly with matching gaps on both edges.
- WebUI keyword matching defaults to OR.
- WebUI grid fetches pages in parallel and further ahead, the metadata panel reuses recent results, and the viewer shows a loading bar.
- WebUI settings use toggle switches and evenly sized rows.
- Grid and Batch Renamer share one thumbnail cache across sizes.
- Text generation parsers expand lists of objects into indexed keys (`parent/0/child`).
- Path normalization no longer touches the disk, so network and cloud drive names are kept as given.

### Fixed
- Tags from slow collectors (e.g. WD14) were lost when Full Hash updated a file's hash during collection.
- A result for a file removed or moved mid-collection discarded the whole batch.
- The same file could get two different path keys, and case-only renames were missed by file watching.
- Password-protected ZIP entries are skipped with a warning instead of failing collection.
- Batch Renamer thumbnails stayed blurry after raising the resolution.
- WebUI viewer now reports media that fails to load and ignores stale responses.
- The Explorer context menu leaked shell extension objects on each use.

### Removed
- Migration of legacy plugin enable settings and old exiftool key filter settings.

## [v0.7.9]
### Added
- Database Manager: ignore patterns (e.g. `*cache*`, `*.tmp`) exclude matching files and folders in addition to explicit ignore folders.
- Database Manager: existing source, ignore folder, and ignore pattern entries can be edited in place, not just added or removed.
- WebUI metadata panel shows file and source details and which extensions have collected data for the selected item.

### Changed
- WebUI search shows a slim loading bar instead of a spinner while a query is running.
- External tool subprocesses (7-Zip extraction, ffprobe, plugin installs) are tied to Wafer's lifetime and force-killed on timeout, reducing leftover processes.

### Fixed
- exiftool no longer leaves orphaned background processes behind after normal use or an unexpected shutdown, including a shutdown race that could corrupt its process pipe.
- Ignore folders and patterns configured before the app starts are now applied immediately to file watching, not just full scans.
- Fixed a rare crash when a parser plugin's database reader closed while a query was still running.

## [v0.7.8]
### Added
- WebUI: Grid auto-scroll with adjustable speed, stopping on any scroll or key input.
- WebUI: Search keywords can be matched with AND or OR, using a configurable separator.

### Changed
- WebUI search now runs live as you type, with a busy indicator while a search is in progress.
- WebUI key catalog and metadata panel group keys by their source (e.g. exiftool, wd14) instead of fixed sections.
- WebUI folder tree only shows an expand arrow for folders that actually contain subfolders.
- WebUI thumbnails request the resolution their grid cell actually needs instead of a single fixed size.
- WebUI key catalog loads from a background cache, so the search filter popup opens instantly.

## [v0.7.7]
### Added
- WebUI: browser-based access to Wafer with a grid, folder tree, search, and viewer, plus a headless mode and its own management window.
- `duplicate` extension: Full Hash and Duplicate parsers tag files that share identical content hashes.
- Disk-backed cache for media (thumbnails/transcodes) served through the WebUI.

### Changed
- Grid views stop rendering and prefetching while hidden or collapsed, reducing background work.
- Database Manager and Batch Renamer can be opened as standalone windows outside the main Viewer.
- Startup update checks and plugin setup prompts now run through a shared flow used by both Viewer and WebUI.
- Full Hash replaces the scan-time partial file signature with a full content hash, carrying existing tags to the new hash.

### Fixed
- The WebUI reconnects and recovers viewer navigation after a lost backend connection, showing a status banner.
- Dropping malformed clipboard data no longer crashes the app.
- Debounced and throttled UI callbacks no longer run against already-closed widgets.
- Keyboard shortcuts no longer trigger while a text field has focus.

## [v0.7.6]
### Added
- Batch Rename now shows original files and renamed results in separate synchronized previews.

### Changed
- Batch Rename supports configurable layouts, preview sizes, thumbnail rendering, scrolling, sorting, and middle-drag reordering.
- Standalone tools now provide minimize and maximize window controls.

### Fixed
- Minimized video viewer windows release their video output.

## [v0.7.5]
### Added
- Text Generation now parses NovelAI, Stable Diffusion WebUI/Forge, and ComfyUI generation metadata.
- ComfyUI workflows can be viewed and dragged into ComfyUI.
- Metadata Filter lets you allow or block metadata fields for each provider.
- Recollect actions can refresh selected files, folders, or databases.

### Changed
- Database Manager now separates deleting collected data from recollecting it.
- Enabling a parser now prompts to enable its required collectors.
- Plugin Manager remembers active extensions, opens when setup is needed, and offers a restart action.

### Fixed
- Removing filtered metadata and plugin data now refreshes displayed results.

## [v0.7.4]
### Added
- Portable builds can download updates in the Update panel, follow progress, and apply them after restart.
- Portable builds now include an uninstaller that removes the app and can also remove user data.
- `Quit All` command to close all Viewer and Tray processes together.

### Changed
- Restored windows, dialogs, floating panels, and popups are moved back onto a visible screen.
- Grid AutoScroll can loop back to the start, optionally rerunning the current query.

### Fixed
- Quit, restart, and update installs now close leftover windows, floating panels, and background processes more reliably.

## [v0.7.3]
### Added
- Panel menu commands to reset the default layout and recascade floating panels.
- A dedicated Image Spread toggle and a match-size option for aligned multi-page layouts.
- An option to scroll back to the selected item after grid updates.

### Changed
- Normal navigation moves file-by-file while slideshow advances by the visible spread.
- Grid refreshes keep the current scroll position by default.
- Checkable menu entries now reflect the live UI state.

### Fixed
- Renamed files in watched folders recover more reliably.
- Restarting with a panel isolated no longer leaves panels collapsed.
- Deleting a metadata key now requires confirmation.

## [v0.7.2]
### Changed
- Viewer windows keep the correct Windows taskbar identity when opened from the launcher.
- Portable builds no longer bundle test-only files, and the root license notice points to the full license texts.

### Fixed
- Idle rescans recover missed folder changes more reliably.

## [v0.7.1]
### Changed
- Tag and metadata cards now share a searchable list with dialog-based editing, and EXIF and media metadata are editable the same way.
- Collector and parser timeouts are now configured per plugin.

### Fixed
- Heavy metadata indexing is interrupted less often.

## [v0.7.0]
### Added
- Verified downloads with SHA-256 checks for ExifTool, FFmpeg, and video dependencies.

### Changed
- Pending extension installs now run before startup completes, and duplicate install windows are prevented.
- Portable builds ship only the windowed launcher and use the bundled Python runtime for checks.

### Fixed
- File actions now reject archive members and other non-physical paths.
- Video hover playback cleans up more safely.

## [v0.6.19]
### Added
- An Update panel with manual and startup release checks, in-app release notes, download links, and skip or remind-later actions.

### Changed
- Batch Rename defaults to natural-name sorting, supports Enter or F2 to edit, and adds separate cover/contain fits for the left and right previews.
- Panels can run startup actions after the main window loads.
- Portable builds and releases now include release notes.

### Fixed
- Third-party notices are generated reliably on Windows.

## [v0.6.18]
### Added
- A built-in multi-page image viewer with configurable spreads and reading direction.

### Changed
- Archive members and other virtual files render consistently across the grid and viewer.
- Navigation and slideshow follow the active viewer's page count for multi-page spreads.
- Batch rename previews keep sort order, defer rebuilds while editing, and add restore actions.
- Plugin enable/disable choices persist more reliably across restarts.

### Fixed
- If a renderer fails to open a file, Wafer continues to the next one instead of stopping.

## [v0.6.17]
### Added
- A destination chooser when a grid drop falls back to the selected folder.

### Changed
- Refreshed the default key and mouse presets with folder navigation, mark toggles, and updated grid/viewer actions.
- Grid and folder-tree drops resolve to the nearest visible target.
- Folder-tree navigation moves between sibling folders and defers reloads while editing.
- Rename preview thumbnails load at higher detail.

### Fixed
- Drops now reject archive paths as destinations and use physical source paths.
- Folder deletions are handled correctly even when watchers mislabel them.

## [v0.6.16]
### Added
- Marks can be stored per path or per file content, with conversion between the two.
- Grid badges and overlays for marks, with visibility and size controls.
- A NOT operator for subtracting a filter's results from a search.

### Changed
- Metadata panels now use a unified scope-aware card layout.

### Fixed
- Watched-folder moves are inferred more reliably from delete/create pairs.
- Key suggestions respect subfolder and contained-file options.
- Reloading folders keeps the current scroll position.
- Plugin Manager README previews no longer error on stale updates.

## [v0.6.15]
### Added
- A color search extension: stores image palette tags and searches by color similarity, with swatches you can apply to queries.

### Changed
- Renamed the ai_tagger extension to wd14 to match the model it provides.
- New searches and saved presets now default to unsorted instead of path order.

### Fixed
- Check All and Uncheck All in the ExifTool key browser now apply only to filtered keys.

## [v0.6.14]
### Added
- A command to move to the previous or next file based on the clicked side of the viewer.

### Changed
- Opening a new viewer reserves the newest free workspace slot.
- Refreshed the default presets with shortcuts for marks, clipboard actions, binding settings, panel solo, and mouse-position navigation.
- Portable builds now ship the Japanese README and cleanup script.

## [v0.6.13]
### Changed
- Collector and parser workers now shut down cleanly before forced termination.
- Reordered the main toolbar and stopped the combo box from changing on scroll.

### Fixed
- ExifTool, ZIP, and ML collectors release background resources on shutdown.

## [v0.6.12]
### Added
- A copy/move chooser for grid and folder-tree drops, with a saved default.
- An option to decouple database refreshes from auto-executing searches.

### Changed
- Copy and move progress shows real progress, supports cancellation, and handles cross-device moves.
- Tag edits refresh marks without rerunning the whole search.

### Fixed
- Internal copy drops are accepted and drops finalize cleanly.
- Scanner updates skip unsupported files.

## [v0.6.11]
### Changed
- Changed the source license from Apache-2.0 to LGPL-2.1-or-later and updated the related docs.
- Reorganized the bundled license files.

## [v0.6.10]
### Added
- Panel solo commands to isolate a docked panel or maximize a floating one.
- Search controls for including archive members as their own list.

### Changed
- The right-side toolbar now opens the Query menu.
- Watched-folder cleanup handles renaming or removing whole source trees.

### Fixed
- Improved ZIP member handling for legacy encodings and malformed entries.
- Nested folder moves inside the watched root rename correctly.

## [0.6.9]
### Added
- A ZIP extension that indexes archive members as browsable virtual files.
- Standard file fields (path, name, size, dates, hash) now resolve directly from the database for faster queries.

### Changed
- Database schema updated for faster common queries and sorts.
- Schema changes now migrate existing data instead of dropping it.
- Renames now propagate to files inside archives.

## [v0.6.8]
### Added
- Editable metadata: add, rename, delete, and lock your own metadata keys alongside tags.
- Centralized plugin-kind labels and colors shared by the loader and Plugin Manager.
- Reusable anchored popups with screen clamping.

### Changed
- Plugin Manager badges render with consistent labels and colors.
- The metadata panel separates standard file fields from tags and metadata, and the add dialog targets tags or metadata by context.

### Fixed
- Locked metadata is preserved during collection and cleanup.
- Tag and metadata edits keep overlays and reloads in sync.

## [v0.6.7]
### Added
- A workspace system that saves and restores window state as slots and UI/path/filter presets.
- A workspace toolbar and commands for saving, applying, and managing presets.
- Recursive expand/collapse in the folder tree via Shift-click.
- App settings now sync across open viewers.

### Changed
- Replaced profiles with workspace slots; the viewer now uses slots for restore.
- Search rows support enable/disable, reorder, and insert actions.
- Plugin UI state is saved and restored more consistently.

### Fixed
- Tag edits refresh the current search so marks and overlays stay in sync.

### Removed
- The old profile and bookmark storage, replaced by workspace slots and presets.

## [v0.6.6]
### Added
- A shared dialog for viewing full metadata values, with copy actions.

### Changed
- Tag-key lookups support full-database and path-restricted fetches.
- Mark overlays reload from a whole-database cache and ignore stale results.

## [v0.6.5]
### Added
- A mark system: user-defined named, colored marks with grid badges, filtering, and a side-panel toggle.
- Inline tag editing in the metadata panel: add, delete, rename, and lock tags.
- A custom color picker with recent colors.

### Changed
- User-locked tags are preserved during collection.
- The metadata panel adds tag and reload actions and separates tags from metadata.
- The log panel is now theme-aware with smarter auto-scroll.

## [v0.6.4]
### Added
- A Florence-2 captioner extension with multiple caption modes and settings, replacing the BLIP captioner.
- Extension installs now run at startup from a queue instead of in-process, with progress, cancel, and failure tracking.
- Install confirmation and warnings for heavy extensions.

### Changed
- Simplified the installer and inverted install UX: installs are queued and applied at startup.
- Startup spawns the tray first, then loads plugins after installs complete.
- Restart paths now wait for clean process termination.

### Removed
- The BLIP captioner extension, replaced by Florence-2.

## [v0.6.3]
### Added
- A reusable searchable metadata widget with live search and highlighting, shared by extensions.
- The tray menu now auto-discovers all registered menu groups.

### Changed
- Renamed builtin command files for consistency and consolidated related commands.
- The tray menu is built dynamically instead of from a fixed list.
- Grid on-appear callbacks fire only after content is rendered.

### Removed
- Redundant per-extension metadata widgets, replaced by the shared one.

## [v0.6.2]
### Added
- An image-loader plugin type so images can be loaded without depending on Qt.
- A WD14 Tagger settings panel with live preview and configurable thresholds.

### Changed
- The grid thumbnail pipeline now merges widget plugins and image loaders by priority.
- WD14 tagging respects configurable thresholds, rating mode, and a blacklist.
- Renamed the Dev Log panel to Log.

### Removed
- The old per-type thumbnail plugins, replaced by the image-loader system.

## [v0.6.1]
### Added
- Per-plugin INI configuration with live propagation to running collectors.
- A BLIP settings panel with live preview and adjustable parameters.
- Cancellable installs with a cancel button in Plugin Manager.
- Automatic shutdown of background processes when the broker becomes unreachable.

### Changed
- Collector and parser notifications can carry a payload.
- Restart scope is tracked per change, showing whether the viewer, tray, or both need to restart.
- Model downloads now run alongside package installation.

### Fixed
- Corrected a filter scope attribute name.

## [v0.6.0]
### Added
- A portable build system that bundles Python and C# launchers instead of PyInstaller.
- Extension requirements now pin shared dependencies per extension.

### Changed
- Rewrote the plugin installer to use a single shared packages directory with conflict resolution.
- Simplified path and version handling for portable builds.

### Removed
- The PyInstaller build setup.

## [v0.5.9]
### Added
- A BLIP captioner extension for generating image captions, with GPU/CPU fallback and caching.
- Optional crash logging via an environment variable.
- Automatic cleanup of outdated embedded Python runtimes.

### Changed
- Renamed "Detacher" to "Parser" throughout.
- Upgraded the embedded Python to 3.11 and raised the minimum version to 3.11.
- Keep the 5 most recent logs.

### Removed
- The old detacher packages, replaced by parser.

## [v0.5.8]
### Added
- Restart commands (all, tray, viewer) under the Window menu.

### Changed
- Reorganized the tray menu into Viewer, Database, Window, and Tray groups.
- Moved Help (README, About) into its own menu group.

### Fixed
- Plugin Manager collectors tab refreshes on open and preserves state.
- Corrected README release links.

## [v0.5.7]
### Added
- New databases seed enabled collectors from global defaults.
- Multi-select ignore, copy/paste, and multi-delete for path lists in Database Manager.

### Changed
- Renamed "Purge" to "Delete" across the UI and internals.
- Database creation now runs in the background.

### Fixed
- Plugin installer now works in packaged builds.
- Video viewer loop default.

## [v0.5.6] - 2026-04-12
### Changed
- README formatting and content updates

## [v0.5.5] - 2026-04-12
### Changed
- GitHub Actions `build.yml` workflow configuration updates

## [v0.5.4] - 2026-04-12
### Fixed
- Minor code and tooling fixes across dialogs, metadata panels, and build scripts.

## [v0.5.3] - 2026-04-12
### Added
- ExifTool and FFmpeg extensions with auto-downloaders.
- A ComfyUI metadata parser.
- A metadata panel plugin system.
- A profile system with JSON persistence.
- A database data tab for per-prefix inspection and cleanup.
- A Markdown viewer and a metadata key browser.

### Changed
- Renamed Session to Profile throughout.
- Reorganized UI code into a top-level UI package.
- Image EXIF extraction now goes through the ExifTool extension.

### Removed
- The old session storage, replaced by profiles.

## [v0.5.2] - 2026-04-06
### Added
- Version management.

## [v0.5.1] - 2026-04-06
- Initial public release.
- Core viewer with grid, image/video preview, and file viewer.
- Plugin architecture with auto-discovery.
- SQLite metadata database with background indexing.
- Multi-process IPC.
- Command and key/mouse binding system.
- Bundled extensions: image, animated, video, wd14, filters, layouts, prompt parser.
- Batch renamer with preview.
- Theme and translation support.
