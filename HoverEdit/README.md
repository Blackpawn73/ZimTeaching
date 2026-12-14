# HoverEdit 0.11.3 for Zim Desktop Wiki · Public beta

Hover over a link to edit one section of a linked page. The source remains a normal Zim notebook. The link picker works in the main editor and in writable popups. Stable block marking tested with Zim 0.76.3 and 0.77.2 and ZimFold 0.6.0 on Linux. Windows and Wayland remain unverified.

[Download this release](https://github.com/Blackpawn73/ZimTeaching/releases/tag/v0.1.0-beta.2) · [Installation and optional preview tools](https://github.com/Blackpawn73/ZimTeaching/tree/v0.1.0-beta.2#installation) · [Try the demo](#try-the-lecturelab-notebook)

## Web images and large articles in 0.11.3

Hover over an article and choose **Fetch preview**. Text appears while pictures load. Use **‹** and **›** to browse up to three illustrations. Click a picture to expand it and its caption. Click again to reduce it, or use **Hide images** to focus on the text. Prepared pictures are also available in ZimSlides during the same session.

For longer pages the reader uses the first 1 MiB of HTML and marks the result as an excerpt. Wikipedia previews prioritize article paragraphs over menus and language links. Some page layouts, tables and equations do not carry over. Use the header arrow to check the original article.

## Page text and large PowerPoint slides in 0.11.2

Click **Fetch preview** to read headings, paragraphs and lists directly in the popup. Scroll down for more. On public GitHub Discussions lists, select a topic to open that discussion in your browser. The preview uses static HTML up to 1 MiB and shows up to 80 text blocks or 24,000 characters, or up to 60 discussion titles. The site may supply only a summary. HoverEdit does not run JavaScript or sign in. The header arrow opens the original page.

HoverEdit reads PowerPoint XML in 64 KiB chunks. A single XML part larger than 8 MiB no longer prevents preview. The overall deck limits below still apply.

## PowerPoint link fix in 0.11.1

PPTX links can point to local files outside the notebook, including `~\Documents\lecture.pptx`, `~\Desktop\lesson.pptx`, a locally synced OneDrive folder, `D:\Course Files\lecture.pptx`, or a local `file:///C:/Course%20Files/lecture.pptx` URI. Append `#slide=2` to preview a particular slide. Select **Preview this file** once per trusted deck in the notebook session. Use a file that is available locally. UNC shares and web-based PowerPoint viewers are excluded from local conversion. Plain page names such as `lecture.pptx` still refer to a Zim page. For an attachment, use `./lecture.pptx`.

**Tools → Prepare presentation** displays the loaded plugin version, detected LibreOffice and Poppler executables, and any hover preferences that prevent a normal hover. The PPTX row should show **Approval required** before you select it. A **WEB** row is a website. If the file link is missing, check its target using Ctrl+L and confirm it is a link in the current page.

## Try the LectureLab notebook

Extract the plugin ZIP and the optional demo ZIP into separate locations. Upgrade the plugin using the Windows instructions below. Open **LectureLab/notebook.zim** in Zim. The notebook includes a three-slide PowerPoint, a PDF, a PNG, a CSV, web links and a deliberately missing file. The **Web examples** page has an illustrated lesson about photodiodes and image sensors.

1. Hover over **Jump to slide 2**. Click **Preview this file** for a trusted presentation. Use ‹ and › to move between slides. The original deck stays unchanged.
2. Hover over **ZimTeaching on GitHub**. Click **Fetch preview** to read the page excerpt. Nothing is downloaded by hovering alone. The header arrow opens the website in a browser.
3. Choose **Tools → Prepare presentation…** on the source page. Tick the deck links and any website you want to contact, then choose **Prepare selected**. The report lists each result. A missing PDF in this demo is intentional.
4. Keep Zim open, start ZimSlides and hover over those same links. The editor and presentation share the notebook's session cache. Re-run preparation after restarting Zim.

### PowerPoint

Use Ctrl+L to link a local file such as `./photons.pptx` or `./photons.pptx#slide=2`. Downloads links such as `~/Downloads/lecture.pptx#slide=24` work too. The suffix selects a one-based slide number in HoverEdit. Use the popup's Open button to launch the original without the suffix. Previewing a deck enables other slide links to that file in the same notebook session.

- Full visual previews require LibreOffice with Impress and the two Poppler utilities described below. Install LibreOffice from [the project's download page](https://www.libreoffice.org/download/download-libreoffice/). Restart Zim completely after installation. HoverEdit checks standard Windows LibreOffice installation folders and PATH. Microsoft PowerPoint by itself does not provide this converter.
- On first use, HoverEdit examines the PPTX, converts a temporary copy with a separate LibreOffice profile and uses Poppler to render the selected slide. This can take several seconds. There are no transitions, animations or video playback. Fonts, equations and layouts can differ. Use a PDF exported from PowerPoint when precise layout matters.
- If the converter or renderer is unavailable, the viewer tries to show slide text. Decks with hidden slides, linked media or embedded objects can also fall back to text. Encrypted files and legacy PPT are unsupported. Large, damaged or unusually structured decks can be refused. Limits include 128 MiB input, 320 MiB uncompressed, 1,000 slides and 64 MiB converted PDF.
- Select only files you trust. Conversion uses local programs with your user account. The separate profile does not sandbox LibreOffice. Temporary PDFs are outside the notebook and normally removed when the session is released. An interrupted process can leave temporary files.

### Web cards

Use HTTP or HTTPS links to public websites. Fetching sends the link including its query to the destination and may request up to three JPEG or PNG images (1.5 MiB each) from the same origin. On Wikipedia only, thumbnails may also come from thumb.wikimedia.org or upload.wikimedia.org over HTTPS. Failed or oversized images are skipped. No browser cookies or JavaScript are used. Standard ports only. A configured proxy may handle DNS and network access. Other domains, sign-in walls and dynamic pages can prevent a preview. Use **Open in browser** for the original page. Web previews need curl (on Windows, the system curl.exe). Disable web cards separately in HoverEdit preferences.

### Preparation and privacy

Preparation checks direct links on the entire current page, including notes outside slide markers. It checks page existence, not individual anchors. It does not recursively crawl linked pages or verify unchecked links. Select the exact slides and PDF pages needed in class. Web, Downloads and PowerPoint entries start unchecked. Selecting them explicitly authorises fetching or local loading. Stopping prevents further queued jobs. A request or conversion already running may finish.

Web cards are kept in memory per open notebook (up to 64 cards and 32 MiB of decoded web images). Prepared page images are compressed in memory with bounded caches (up to 80 entries or 64 MiB per file worker). Old entries may be evicted. Original local files must remain available. Reload an attachment after changing it. The refresh button on a web card makes a fresh request. The cache is temporary and is not included in the notebook.

## Downloads links in 0.10.1

Hover over a link such as `~\Downloads\paper.pdf` or `~/Downloads/paper.pdf#page=2` and click **Preview this file** once. Later hovers in that notebook, including ZimSlides, use that approval until you quit Zim or disable HoverEdit. Approvals are specific to the file path. Links inside the notebook work as before. Other home folders and network paths remain excluded.

If the PDF tools are missing from the environment Zim inherited, HoverEdit also checks standard WinGet installation folders. Windows needs testing.

## File previews

Hover over a **local attachment link** in a page, a page preview or a ZimSlides presentation. Use **Pin** to keep it visible, drag the bottom-right grip to resize, and use **−** and **+** to zoom. The middle button resets the zoom. The circular arrow reloads from disk. The arrow in the title bar opens the original in its associated application. **Esc** closes the preview.

Use Zim's link dialog (Ctrl+L) and put a path such as `./plot.png` in the link field. A bare name like `plot.png` is a page name in Zim. Link the file as text to test this feature. An image embedded directly in the page is a different object.

| Example link target | Preview |
|---|---|
| `./plot.png`, `./photo.jpg` | PNG, JPG/JPEG, BMP and first frame of a GIF. Fit to window by default. |
| `./report.html` | Static text, headings, lists, simple tables and up to four local raster images. Scripts, frames, stylesheets and remote images are ignored. Dynamic charts require the original browser. |
| `./measurements.csv` | Aligned columns for CSV, semicolon-separated files and TSV. First row treated as headings. Up to 150 rows, 20 columns, 96 characters per cell. |
| `./notes.txt`, `./model.md` | Plain text and Markdown source. Up to 128 KiB. UTF-8, BOM-marked UTF-16 or Windows-1252 fallback. |
| `./lesson.pdf#page=2` | Open the preview at page 2. Use ‹ and › to turn pages and scroll to read a tall page. Omit the fragment for page 1. The popup Open button opens the original file. Zim's ordinary link click may treat the page suffix as part of the filename. |

**PDF support** uses Poppler's `pdfinfo` and `pdftoppm` command-line tools. They are optional and are not included. On Windows, check with `where.exe pdfinfo` and `where.exe pdftoppm`. Install both tools from a trusted source and include their bin directory on PATH, or keep the complete Poppler installation with both executables under `%LOCALAPPDATA%\Programs\poppler\Library\bin`. Quit Zim including the tray process and restart it. Without Poppler, use the popup's Open button. An installed desktop PDF viewer alone does not provide these two tools.

**Test notebook** — Extract the separate demo ZIP outside the plugins directory. Open `LectureLab/notebook.zim` in Zim. Try the file links on Home and the Wikipedia links on Web examples. With ZimSlides 0.4.2 enabled, start a presentation from Home and hover over the same links.

**Scope** — Local notebook attachments and approved files in the local Downloads folder are eligible. No automatic URL fetching. Previewing files does not edit them. Open originals only if you trust them, especially HTML files. Image limits are 12 MiB and 16 megapixels. The display copy is downsampled to at most 2400 pixels on the longest side. PDFs up to 64 MiB use a page bitmap up to 1800 pixels. Results are cached in memory. Disable file previews separately in HoverEdit preferences. Existing page hover and inline features remain available.

## Keeping excerpts aligned

Excerpts follow their links as you type or scroll. Version 0.9.5 fixes the jump that could occur when pressing Backspace on a blank line directly below a transclusion in a scrolled page. Backspace still edits the page normally. Keep the reference on its own line. Existing references need no conversion. If you have ZimSlides 0.4.2 and ZimFold 0.6.0 enabled, folding a heading on a slide hides the excerpts under it until you reopen that section.

## Insert content inside a transclusion

Click **Edit**, then use the draft's **Insert** menu or a shortcut. These actions target the page named in the draft header. Save with **Ctrl+S** and follow the source link to check the result.

| In the draft | How it works |
|---|---|
| Ctrl+L | Insert a link with Zim’s dialog. Select text first to use it as a label. In formatted mode, place the cursor inside a link to edit it. |
| Ctrl+Shift+H | Search the linked page with `#`, the notebook with `##`, or stable IDs with `@@`. Press Enter to add a link. Nested transclusions are disabled in this picker. |
| Ctrl+E | Insert a LaTeX equation. In a formatted draft, place the caret immediately before or after a rendered equation, or select it, to edit it. |
| Insert → Image | Choose a PNG, JPEG, GIF or BMP. The draft imports a static PNG copy. |
| Ctrl+V | Paste plain text or an image. If both are offered, use **Insert → Paste image** to choose the image. |

For equations, enable Zim’s **Insert Equation** plugin and make sure `latex` and `dvipng` work in Zim. Enter a formula such as `E=mc^2` in the native editor. The Ctrl+E binding is local to the focused inline draft. The main editor and hover popups retain their configured shortcuts.

**Files and undo.** Images and equations are staged until Save. Cancel discards them. An equation edit creates a fresh PNG and TeX pair, leaving the previous pair available to any other references. Undo Save restores the previous wiki text and keeps attachment files on disk. Check for other references before deleting unused files. Zim stores the note and attachments in separate files, so an interrupted write can leave extra files. Use a local notebook. Draft limits are 24 staged items and 24 MiB of encoded images, including items retained for local undo. Save and reopen to reset these limits. The Copy button copies markup only. Recovery files can contain readable text, equation source and encoded images.

**Windows icons.** Insert inline, search, the excerpt header and its controls use built-in icons. The arrow at the start of the source link uses a symbol font on Windows. The stored marker stays `↳ `. The stable block action continues to work without Python's uuid module.

## Faster inline saves

Save and Undo Save update matching excerpts in the current view as soon as the source is verified. Other pages keep their previews. If a separate program changes an attachment, click the refresh arrow to reload it. Very large source pages can still pause the editor during validation and storage.

Inline drafts support Zim wiki links such as `[[Noise Physics#shot-noise|Shot noise]]`. For tables and other complex objects, use a writable popup or the source editor.

## Edit a linked excerpt in place

Try **HeadingDemo/notebook.zim** in a disposable copy. On Home, click **Edit** beside Shot noise. Add a sentence beneath the equation, then press **Ctrl+S**. Open Noise Physics to see the change. The Home page still contains only its link.


| Action | Result |
|---|---|
| Edit | Start a private draft inside the excerpt. The header names the source. |
| Ctrl+B / Ctrl+I | Bold or italic in a formatted draft |
| Ctrl+Z / Ctrl+Shift+Z or Ctrl+Y | Undo or redo within the focused draft |
| Save, Ctrl+S or Ctrl+Enter | Save to the linked source through Zim and refresh the other excerpts |
| Esc or Cancel | Close a clean draft. Confirm again to discard changes |
| Copy | Copy the draft as Zim wiki text for comparison or recovery |
| Curved undo arrow | Reverse the last inline save from this card if the source is unchanged |

Click in the draft before using shortcuts. Moving focus away does not commit a draft. The normal Zim editor and hover popups retain their own autosave and undo behavior. The undo arrow lasts only while that card remains loaded. A new inline save on it replaces the previous undo point.

**What can be edited.** Edit the body of a unique heading including its subsections, a marked paragraph or one marked list item. The heading title or the marked line's prefix and trailing ¶ remain outside the editable area. Keep marked lines to one logical line. A section may contain multiple lines. Use the source editor for changing a title, removing existing objects, inserting tables, moving anchors, replacing a whole page, deleting a block or editing a same-page reference.

The editor shows formatted text when Zim can reproduce the starting wiki fragment exactly. It reuses loaded thumbnails for saved images and equations. If formatting cannot round-trip, or an object is unsupported, the footer says **Wiki text** and shows the native markup. Use the Insert menu for new content. Edit existing equations in formatted mode or on the source page. Keep existing object and anchor markup intact. The inline limit is 16,000 wiki characters or 250 logical lines, within a 256 KiB source. Use the full editor for larger notes.

### Competing edits and recovery

- Finish other edits of the linked source before starting. A source open in another Zim editor or popup, a pending write, ambiguous headings or an unavailable block can prevent inline editing. Mark repeated headings individually.
- If someone changes any part of the source after you start, Save refuses to overwrite the change. Use **Copy**, discard the stale draft, reload the source in Zim, reopen the excerpt and reconcile the changes. A normal failed write keeps the draft for retry. Check the source first if verification fails after saving.
- If leaving the page, removing a reference or disabling HoverEdit destroys an unfinished draft, the plugin attempts to save it in the Zim cache under **hoveredit-recovery/inline-*.json**. Return to the same host and click **Edit** on the same link. A stale recovered draft is copyable and cannot be committed. Saving or explicitly discarding a recovered draft removes its recovery file. The cache holds readable text outside the notebook. Use the Zim debug log to find the exact path if a link was moved or deleted.
- This is best-effort recovery on orderly teardown. A crash or unwritable cache can lose unsaved text. The change checks use the entire source file and Zim's native revision check. They do not lock out another process. Avoid simultaneous editing via sync clients. Zim can normalize markup and whitespace when storing a page. Back up your notebook before testing.

## Stable references

1. Place the cursor on a heading, a paragraph or a list item in the **source**. Choose **Insert → Mark Stable Block…** in the main editor or in a writable popup. Confirm **Mark block** and save. This adds a native Zim ¶ anchor at the end of the line in a single undoable edit.
2. In the **destination**, press **Ctrl+Shift+H** and type `@@` followed by a few words from the block. The bottom of the picker shows **Stable ID** and the exact target. Ordinary search finds marked blocks too.
3. Press **Ctrl+Enter** for an excerpt or **Enter** for a link. Hover over the link to edit the original. The excerpt refreshes on save. The link label is ordinary text and can stay the same after a rename.

Open **HeadingDemo/notebook.zim** and follow **Stable blocks**. Rename *Exposure model* on *Lab record* while preserving its ¶ and save. The link still says *Exposure model*, and the excerpt shows the revised heading. Try moving the marked list item with ZimFold. The reference follows it.

### What stays stable

- **Keep the ¶ with its text.** A marked heading includes its subsections. A marked paragraph or list item covers one logical line, including soft wraps. A hard return splits a block. Children of a marked bullet are separate. A paragraph or bullet opens in its full source page at the anchor.
- A reference uses a page name plus an ID, for example `↳ [[Lab record#he-8b3079af52014afd|Exposure model]]`. Move the text and anchor together **within that page**. Moving just the block across pages requires relinking. If moving an entire page, use Zim's update-links option.
- Marking a source leaves existing name-based links unchanged. Reinsert those you want to stabilize **before** renaming. Search and preview never add anchors by themselves. Existing unique anchors in headings or on a separate line immediately below them are recognized.
- Copying a block with its ¶ onto the same page duplicates the ID. HoverEdit warns on the ambiguous excerpt and refuses to open it for popup editing. Delete the copied ¶ and mark that copy separately. Zim's own link navigation may still go to the first occurrence.
- For unmarked headings the picker keeps Zim's name-derived behavior. Headings with identical titles can be distinguished by marking each one. The ID appears in the link preview. Keep backups when trying the experimental build.

## Upgrade on Windows

1. Save your notes. In **Preferences → Plugins**, open the plugins folder. Quit Zim completely, including the tray process.
2. Back up **hoveredit** outside the plugins folder. Leave your working **zimfold** 0.6.0 folder in place.
3. Extract **HoverEdit-0.11.3-plugin-only.zip**. Copy the whole **hoveredit** folder into the plugins directory. Check for `plugins\hoveredit\__init__.py`, with `filedata.py`, `fileview.py`, `icons.py`, `draftinsert.py`, `attachments.py`, `revision.py`, `inlineedit.py`, `blocks.py`, `mark.py`, `inline.py`, `excerpt.py`, `media.py` and `picker.py` alongside it.
4. Restart Zim and enable HoverEdit 0.11.3. ZimFold 0.6.0 is optional. If upgrading, no preference reset or notebook conversion is required.

## Put a live excerpt into a note

1. Place the cursor on a blank line in a note or an editable popup. Press **Ctrl+Shift+H** and search for a heading or page.
2. Select the result and press **Ctrl+Enter** or click **Insert inline**. Plain **Enter** still inserts an ordinary link. From a nonempty line, the excerpt goes below the whole line and preserves any selected text.
3. Hover over the blue link to edit the original as usual. Saving the source in Zim refreshes the excerpt. Use the circular arrow for a manual refresh of the current view, or the adjacent arrow to open the source page.
4. To turn an excerpt back into a link, remove the arrow and its following space. To expand an existing native link, put it alone on a plain line and add `↳ ` immediately before it. Keep the line free of trailing spaces and punctuation.

The host note stores only a reference such as `↳ [[Noise Physics#shot-noise|Shot noise]]`. The excerpt disappears when the plugin is disabled. Normal Zim search, export, copying and printing use the underlying link. There is no pasted copy to keep synchronized. **Ctrl+Z** undoes a new insertion in one step.

**Try it safely.** Open **HeadingDemo/notebook.zim** from the source archive. Edit a sentence in the Shot noise popup, close it and check the excerpt. Collapse its heading with ZimFold and expand it again. The same notebook works with HoverEdit alone.

### Formatting and attachments

- Headings, bold, italics, highlights, strikethrough, code, superscripts and subscripts are displayed in the excerpt. Lists keep their hierarchy and markers. Styling is simplified.
- The display uses the image that Zim Equation Editor has already saved. It does not execute TeX. If the rendered file is missing, open the original page and regenerate the equation there. Ctrl+E in the inline draft opens the equation editor.
- Attachments are resolved from the linked page. Only relative paths inside a local notebook are eligible. Supported formats are PNG, JPEG, BMP and GIF (static frame), subject to the installed GTK image loaders. Web addresses, absolute paths and UNC locations are excluded. Open the source for full resolution.
- Up to six images can appear in each excerpt. Thumbnails fit within 540 by 140 pixels before orientation adjustment. Individual files are limited to 12 MiB, 16 megapixels and 20,000 pixels on either side. Use the refresh arrow after replacing a picture outside Zim. If you preserved both file timestamp and size, restart Zim to clear the cache.

### Scope and limits

- A card starts in display mode. Eligible references have an Edit button. It shows a page, a heading with its subsections or a single marked line. A scrollbar handles long excerpts. Link labels are underlined and passive. Tables and other unsupported objects appear as placeholders. Excerpts do not recursively expand other excerpts.
- Same-page heading references work. A link to the entire current page shows a message. If a target is missing, HoverEdit shows an explanation. The native source link remains available. An explicit ID immediately below a heading can keep a link stable across a title change. An implicit link can break on rename and duplicate headings resolve to the first match.
- Refresh uses the current Zim copy, including unsaved edits if available. Changes made outside Zim may require reloading the source in Zim first. Keep a backup when trying this experimental build.
- The first 24 matching lines per view get cards. Each excerpt shows up to 100 lines or 6,000 characters. The input limit is 256 KiB for a file or 262,144 characters for an open buffer. Larger sources remain accessible via their links. Very narrow views may hide cards. Windows and high-DPI behavior still need a user check.

## Search the whole notebook by heading

1. In the main editor or a writable popup, press **Ctrl+Shift+H** or choose **Insert → Page or Heading Link…**. Ctrl+L still opens Zim’s standard link dialog.
2. Type words from the heading, for example **shot noise**. The picker searches across the current notebook. Heading rows show the level on the left and their source page on the right. The bottom line previews the exact link.
3. Use the arrow keys to choose the intended result. Press **Enter** to insert the link or **Esc** to cancel. Hover the inserted link to see the original section.

| Search | Scope |
|---|---|
| `shot noise` | Pages, headings and marked blocks throughout the notebook |
| `@@` or `@@dark frames` | Stable references only, optionally filtered by text or ID |
| `##shot` | Headings only, throughout the notebook |
| `#shot` | Headings on the current page |
| `Noise Physics#shot` | Headings on a named page |
| `measurements shot` | A combination of words from the source page and the heading |

If you know the page, choose a **Page** result and press **Tab** to browse its headings. To supply your own label, select a short plain-text phrase before opening the picker. The selection becomes the link label. Avoid mixed formatting. Multi-line selections, list markers and embedded objects are excluded.

On the first notebook-wide query a local reader checks indexed pages in the background. Results appear as pages are read. Wait for the progress message to clear if a title is missing. Later searches in the same session reuse headings from unchanged pages. Reopen the picker after edits. It shows up to 50 heading matches and 30 page matches. Add words to narrow the search. A page title identical to its page name is shown as a page in mixed results. Use `##` to include it as a heading.

Example output is `[[Noise Physics#shot-noise|Shot noise]]`. Zim chooses the path relative to the source. For identical headings, mark each title separately and choose the desired ID.

## Hover over a heading

- The editor opens the heading, its body and deeper subsections. The next heading at the same or a higher level is outside the preview. Click to edit. **Full page** returns to the complete linked page. A plain page link still opens the full page.
- Use **Ctrl+hover** to visit another section in the same popup. Back and Forward retain section targets. Ctrl+E and the ZimFold movement shortcuts continue to apply to the focused editor.
- The popup writes directly to the linked note. The host page contains only a link. There is no permanently expanded inline copy.
- A first-level heading reference to a page already open in an editor is a read-only snapshot of that section, including unsaved text. Close and reopen it to refresh. A circular reference further down the popup chain offers a return to the existing editor.
- Without ZimFold, an independent preview scrolls to the heading in its full page. An empty section also uses this fallback. A missing anchor shows a warning and opens the available page. An ordinary inline anchor keeps its usual navigation.
- Zim derives implicit IDs from the heading text. Renaming the target heading may invalidate a link. If two headings produce the same ID, the picker shows the first only. For a durable reference, put a unique Zim anchor immediately below the heading on its own line, for example `{{id: shot-ref}}` in the wiki file. Use a link such as `[[Noise Physics#shot-ref|Shot noise]]` via the normal Ctrl+L dialog. The picker prefers an explicit ID when available.
- The source archive includes **HeadingDemo**. Open its notebook to see an equation and a graph. To add another reference, search **Band gap** and choose the heading from **Materials**.

## Folding in HoverEdit popups

Enable both ZimFold 0.6.0 and HoverEdit 0.11.3. Hover over a page link. Blue buttons beside headings and parent list items work in the first popup and in nested popups. Clicking an arrow gives that editor focus. Hovering alone leaves keyboard focus where it was.

- Click in the popup before using keyboard commands. Ctrl+Shift+Space toggles the current branch, Ctrl+Shift+F7 collapses everything and Ctrl+Shift+F8 expands everything. Zim's customized folding shortcuts apply too.
- Hover over a link inside the popup to nest a second preview. Hold Ctrl while hovering to follow the link in place. Use your Zim Back shortcut to return. Press Esc to close one level or Shift+Esc to close the chain.
- If Ctrl+E is assigned to Insert Equation, it targets the focused writable popup. Folding has no effect on existing key assignments.
- ZimFold reuses the saved layout for that page in popups, the main window and detached windows. Turn off remembering in ZimFold's configuration if you prefer temporary folds.
- A regular read-only preview can fold. If another Zim window already owns the same page buffer, its shared read-only preview has no separate folding controls. This protects that window's selection and visibility settings.
- Both plugins still work independently. With just one enabled, folding inside popups is unavailable.

## Follow links in the same popup

1. Hover over **Research** in the demo notebook. Move the pointer into the preview.
2. Hold **Ctrl** and hover over **+Image Sensors** until the preview changes. Release Ctrl. Repeat on **Fano Noise**. Each link opens in the same editor. The original notebook page remains on Home.
3. Press your Zim **Back** key three times. From Fano Noise you will visit Image Sensors, Research, then Fano Noise again. **Forward** goes the other way. The footer arrows and position counter show the same history.

Zim’s default shortcuts are **Alt+Left** and **Alt+Right**. If you have assigned **Alt+Backspace** to Back, that binding works automatically. The in-place gesture focuses its editor. If you later move the focus, click in the popup before using Back. The main editor keeps its own history.

Ordinary hover still opens a nested preview. With the optional **Require Ctrl while hovering** setting on, use **Ctrl+Shift+hover** for a nested preview and **Ctrl+hover** for the same popup. In-place navigation works at the nesting limit. Release Ctrl early or leave a link before the hover delay to cancel.

Each popup remembers up to 50 visits while open. A jump saves pending edits first. A failed save keeps the page and history position intact. Following a new link after going Back replaces the forward branch. Closing or detaching a popup clears its temporary history. To stop at the first and last entries, turn off **Wrap Back and Forward at the ends of popup history** in HoverEdit’s preferences.

## Shortcuts and separate windows

Click in the popup where you want to insert or edit text. The focused note receives your editor shortcuts. A hover alone keeps keyboard focus where it was, even if a deeper preview is visible. The **Insert ▾** menu shows assigned shortcuts. Changing a binding in Zim updates subsequent keypresses without restarting HoverEdit.

If you already use **Ctrl+E** to insert equations, try it inside a popup. Enter `E=mc^2` and confirm. The source and image belong to the focused page. The same binding works in new drafts, nested previews and detached windows.

If Ctrl+E edits a link or object instead, check **Edit → Preferences → Plugins → Equation Editor**, then **Preferences → Key bindings**. The equation action in Zim 0.77.2 is `<Actions>/inserted_objects/insert_image+equation`. Assign Ctrl+E there if desired. Zim normally assigns Ctrl+E to Edit Link or Object. HoverEdit reads the current assignment and never changes the map.

Use **Detach** (the new-window icon next to Pin) to save the selected writable preview and open it in a separate Zim page window at the same cursor position. Drag its title bar to move it. You can detach several different notes, follow links with another hover and keep the original note on screen. Detaching a child keeps its parent available. Closing the main notebook also requests a save and close of its detached windows. Close them individually first if a save fails.

## Create pages and insert items

1. Hover over a link to a page that has no content yet. A **New page** preview opens with the notebook’s Zim template. Hovering, focusing the preview and then leaving it untouched keeps the notebook files unchanged.
2. Click where you want to write. Type a line or use **Insert ▾** in that preview. Zim can autosave as you work. **Esc** saves pending changes and closes one level. To keep the template alone, click in the editor and press **Ctrl+S**.
3. To branch from the popup, choose **Insert ▾ → Link** or press **Ctrl+L** inside the editor. Enter `+Measurements` as the link target. Hover the new link. If the parent is `Research:Dark Current`, the new child is `Research:Dark Current:Measurements`. This also works before the parent is saved.
4. Type on the child and press **Shift+Esc** to save and close the chain. Closing saves edits. To reverse an edit, use **Ctrl+Z** before closing.

Use the popup’s own **Insert ▾** for links, images, file attachments, checkboxes, numbered or bulleted lists, horizontal lines, dates and text from a file. Select text and use **Insert ▾ → Format** for text styles or headings. The main window toolbar can target the main note.

Zim supplies additional object types through enabled plugins. Enable **Table Editor** or **Equation Editor** in Zim for their menu items. For an equation, try `E=mc^2` without dollar signs in the standard equation template. Equation rendering needs the same working LaTeX setup as the main window. Image and file dialogs use the linked page as their attachment location when copying files. Zim may create attachments before the note itself is saved.

## Try it in a copy of the demo notebook

The full source ZIP includes `test-notebook/HoverEditTestNotebook/notebook.zim`. If you already have the original demo notebook from v0.1.1, that works too.

1. On Home try **Research:Dark Current** for the creation workflow above. Then rest on **Research** and move into the popup.
2. Hover **+Image Sensors**, then **Fano Noise**, then **Photon Detection**. Scroll inside a preview to find links further down the page.
3. Click in the fourth preview and add a line. Use **Esc** to save and go back one level. Hover the same link again to verify your change.
4. Press **Shift+Esc** to save and close all previews. Open the edited page normally to confirm it was saved.
5. For a circular link, try **Home → Circular:Alpha → Beta → Alpha**. Press **Return to page** to go back to the existing editor.

## Controls

| Gesture | Result |
|---|---|
| Hover over an internal page link | Open a preview after 400 ms. The current editor keeps keyboard focus. |
| Move back from a preview to its parent | An unedited, unpinned child dismisses after the grace period, normally 500 ms. |
| Ctrl+hover over a page link inside a preview | Save edits and follow the link in the same preview. |
| Back / Forward | Move through the focused preview’s history, wrapping by default. |
| Click into a preview | Edit the original linked note. The editor stays open when the pointer leaves. |
| Ctrl+S or Ctrl+Z | Save or undo in the focused editor. |
| Esc | Close the deepest visible level. A focused Find bar or native menu may consume the first Esc. |
| Shift+Esc | Save and close the chain from the deepest page back to the main page. |
| Detach | Open a writable preview in its own movable, resizable Zim window. |
| Pin / Unpin | Keep a preview and its ancestors open across pointer and focus changes. Explicit close, page navigation and plugin shutdown still close them. |
| × on a preview | Close that level and its descendants. |
| Open-page arrow | Save and close the chain, then navigate to the selected page in Zim. |
| Drag the corner grip | Change the preferred size for future previews. Zim settings store the dimensions. |

In **Preferences → Plugins → HoverEdit → Configure**, choose a maximum of **1–6** levels. The main note is excluded. Select **1** to return to single-level behavior. You can also adjust the delays, width and height, require Ctrl while hovering, or switch off editing. On a smaller window, previews can overlap. Use Esc to reveal the previous level.

## Safety and limitations

- Use the demo or a backed-up notebook first. Edits go to the original page. HoverEdit uses Zim's storage format and normal autosave.
- A failed save stops normal dismissal at the affected level. Earlier successful writes remain on disk. Use Zim’s **Save Copy** to a writable location if available, or copy your text to a safe place before retrying. Do not disable the plugin or close Zim during a save error. Emergency copies under the Zim cache in `hoveredit-recovery` are best effort.
- Avoid simultaneous edits by external applications or sync clients and avoid moving pages during a failed save.
- A missing page stays unavailable for editing in read-only mode. Pages over 256 KiB that have no loaded buffer require **Load preview**. A page already open in another Zim window is read-only. Same-page section links use read-only snapshots.
- Nested circular references return to the existing page without relocating its cursor to a different anchor. Anchors on newly opened pages use Zim navigation.
- Pinning works within a single chain. Detached notes can stay open together. One chain of floating previews can be active at a time.
- HoverEdit does not register additional page-view extensions on the embedded editors. Shortcuts cover native editor commands, optional ZimFold actions and registered inserted objects. Window-level commands and unrelated third-party actions are outside that scope. Specialized widgets can behave differently from the main page.

## Troubleshooting and rollback

If the list shows a filename instead of **HoverEdit**, check the folder layout in step 3, then restart Zim. If necessary, open **Tools → View Debug Log** and look for `hoveredit`.

To roll back, save your work, quit Zim, move the new folder out of the plugins directory and put the old **hoveredit** folder back. To uninstall, uncheck the plugin, quit and move its folder out. Notebook files need no conversion.

## License

GPL-2.0-or-later. See LICENSE. Additional technical details, tests and a disposable notebook are in the full source archive.
