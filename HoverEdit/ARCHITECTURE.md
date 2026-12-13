# HoverEdit 0.9.5 architecture

## Model

Zim loads one HoverEditPageViewExtension per registered PageView. The extension owns the root HoverSession. The plugin coordinates one active chain across application windows. A pinned chain blocks a hover in another window until explicitly closed or unpinned.

A session watches its source TextView and owns the controller and PageEditor for its target page. After loading a page, the session creates a child listener even at the depth limit to support navigation in place. Only an actual hover creates the child's GTK popover and native editor. PageView instances are reused per level. Lowering the configured limit closes levels beyond it. Listeners retained for reuse also check the current limit at activation.

The root manages window focus, keyboard signals, notebook changes that affect open editors, and preferences. Child editors stay outside PluginManager registration to avoid recursively installing extensions. The root identifies the focused editor by widget ancestry, dispatches editor shortcuts to that page and routes Escape separately to the deepest visible level. Transient GTK popovers such as Zim's copy-anchor control retain their own focus.

## Stable IDs

An explicit source action in mark.py appends a space and a native anchor with a 64-bit random suffix. It checks editor ownership, source changes and writability again after confirmation. A plain space separates the anchor from the last formatting run to prevent Zim from serializing it inside a link. This action preserves line-level tags. A normal save persists the ID. There is no cross-page transaction, automatic migration or secondary file write.

BlockIndex walks Zim tokens to identify explicit IDs, fallback heading slugs, sibling boundaries and marked logical lines. The picker uses the same interpretation for open buffers and stored pages with anchors. A marked list item includes its own text and marker. Nested children are separate. Only unique explicit IDs are eligible. A repeated ID produces a warning in the excerpt and a placeholder in the popup. Native Zim navigation is independent of these checks.

## Inline excerpts

The picker inserts one user action containing a plain marker and a native link. The view scans for exact paragraph matches after edits. It adds a GTK-only spacing tag over each match and a child of the text window. There are no text-buffer child anchors, synthetic page edits or plugin-specific objects in the notebook. The source remains a Zim page link, so Zim can update it on page moves. This convention reserves any existing lines of the same form.

Each card has an anonymous GTK mark with right gravity at the start of its reference. On buffer edits an urgent idle callback reads the live mark and checks the actual widget allocation against the current text window. This also catches wrapping and viewport movement. The 95 ms scan still handles discovery and spacing repairs. When rebuilding the line map it reserves matching marks before reusing duplicate links. A destroyed card removes its mark.

The card belongs to the text window of GtkTextView. Pass its logical buffer position to add_child_in_window and move_child. GTK applies the text view scroll offset when allocating this child. The allocation check compares the actual rectangle with buffer_to_window_coords, which is already in viewport coordinates. Feeding those coordinates back into move_child would subtract the scroll offset twice.

Each HoverSession owns one InlineView. Buffer replacement detaches the old signal handlers and removes idle callbacks, spacing and widgets. ZimFold visibility changes schedule a layout check. The text window handles scrolling. The view computes actual line heights after wrapping, and gives each card a fixed space to avoid feedback from resizing. Concurrent views of one buffer can each contribute a spacing tag with the same absolute height.

An ordinary Zim save of a referenced page, a notebook move or deletion, or manual refresh triggers resolution. The view coalesces changes and reads one distinct href per GTK idle turn. Duplicate references share work in a batch. Parsing a single source can still block GTK, so the input, output and card count are capped. Reading a loaded buffer directly preserves the source's modified flag. The projection uses native heading IDs and a restricted rich text renderer. It never follows links or invokes object renderers from the excerpt. The separate inline transaction described below is the only card operation that can change the source.

## Pointer focus

The card is a GTK event box inside the parent text view. A child text view handles the original click and can leave it unconsumed. The event box consumes remaining presses, releases and motion before the host Zim text view can grab focus, move the host cursor or activate an underlying link. Explicit clicks outside a card still reach Zim. No timer reclaims focus.

## Inline transactions

revision.py derives an editable range from Zim's canonical wiki text and the BlockIndex. Heading order and levels must match the parsed headings. An explicit anchor must be unique. For a single line the original list prefix and final ID remain outside the range. Parsing and re-deriving the candidate must produce the same prefix, suffix and block kind. The protected sequence must match after accounting for explicitly staged media.

inlineedit.py creates an independent TextBuffer only after Edit. Rich drafts reuse static thumbnails and compare their initial serialization with the requested fragment. If that check fails a plain wiki-text draft is used. The session routes keys to the focused draft before popup and host shortcuts. The display widgets remain in the card and are hidden while the draft is active. Refresh never replaces an active draft.

Commit checks editor ownership, permissions, source identity, a full-file SHA-256 digest and canonical page text before setting the original Page's parse tree. Notebook.store_page manages storage, indexing and notifications. When an exception occurs the plugin compares the disk state before attempting restoration. It never blindly retries a write. Re-reading the result verifies the saved content. Undo holds the prior fragment, target key and saved digest. An attachment edit also records the original protected token sequence. Normalization by Zim, plugin callbacks and external edits in the final check-to-write interval remain possible.

Opening an edit records the protected tokens from a verified disk snapshot. Save parses the proposed full page once, then checks the exact canonical body, region and protected tokens against the draft. The same candidate index serves every projection of that source in the issuing view after verification. A fresh disk snapshot must have the expected format and body after newline normalization. The live page and a second digest must agree. The full index is discarded after refresh.

The issuing view invalidates stale reader entries for this source and handles its notification immediately. It shares projections by anchor. Other views keep their normal Zim notifications. Host typing still coalesces for 95 ms. Save and Undo Save skip unchanged cards and can reuse loaded thumbnails when the ordered visible media descriptors are identical. Manual refresh and ordinary source saves go through the normal media loader.

On orderly destruction, changed drafts are saved as JSON in the local recovery folder with the notebook path, host name, reference, source identity, original digest and edited wiki text. A temporary file and atomic rename protect an existing recovery file. A matching draft can be recovered on the next Edit. The on-disk recovery mechanism deliberately has no per-keystroke journal.

## Draft insertions

The draft supplies the source page, notebook and isolated text view to the native link dialog. Its heading picker disables nested excerpts. The operating system clipboard provides text or pixels. The image chooser imports pixels without linking external paths. The equation dialog uses the installed Zim generator with a temporary preview and a private copy of the input. Rendering happens only during an explicit edit.

PendingFiles tracks random attachment names, PNG bytes, optional TeX, and the original source and digest for replacements. Save parses the complete candidate. The protected-token comparison removes only recognized new images and maps staged equation replacements to their original source. After checking the page and original equation files, it creates referenced attachments exclusively in the local source folder and calls the normal Zim store. If the store fails and the page is unchanged, it attempts to roll back the files it created. If the page changed it leaves them in place. There is no atomic multi-file transaction. Undo restores the previous wiki reference and leaves files available. Recovery JSON includes staged data and is local to the user profile.

## Rendering, caching and ownership

The projection converts native Zim tokens to escaped text and a fixed set of Pango styles. A plain formatted card uses a label. A card with media has a separate read-only GTK text view with pixbufs. There are no embedded Zim editors or executable objects in these views. Fixed spacing varies by content class. GTK window coordinates keep each child aligned through scrolling, zooming and folds.

A source save invalidates references to that page. During one refresh, the reader reuses up to four source token indexes of at most 20,000 tokens each. The cache is discarded at the end of the batch. Moving a marker within its host reuses existing widgets by href. Repeated links are paired in document order.

A single background worker decodes local media near the viewport. It never uses Zim page objects or GTK widgets. Results return to the main loop via a weak reference and request counter. Folded and distant cards release their display images. The shared cache for a root window and its popup chain evicts least-recently-used thumbnails above 64 entries or 6 MiB of pixel storage. Keys include file path, modification time, size, requested dimensions and equation mode. The cache limit excludes active displays, temporary decoder memory, GTK objects, Zim page buffers and undo stacks.

## Heading links

The picker reads the notebook index on the main thread. It uses the live buffer for open pages to preserve unsaved edits and their modified flags. A cancellable reader thread uses the notebook layout and format parser for saved files. It sends only heading and marked line metadata and page identifiers to the GUI. A GTK timer merges batches and preserves a manually selected target. Closing the dialog removes its timer and requests cancellation before the next page. The in-memory cache is keyed by notebook, page name and Zim index modification time. Reopening the picker drops deleted or changed entries. No persistent search database is created.

The dialog keeps insertion marks and rechecks the original page and editor before writing a native link. Page-specific and current-page searches do not require a full notebook scan.

For independent buffers, heading links use the existing ZimFold model. The popup retains the full native page for editing and saving. Saved history positions outside the chosen branch are ignored. Shared heading targets use a private read-only projection from the current owner buffer, without applying visibility tags or moving the owner's cursor. HoverEdit never saves that projection.

## Optional ZimFold integration

PageEditor requests a lightweight folding surface from the enabled ZimFold plugin after loading an independent page buffer and before navigating to an anchor. The surface adds no global actions. PageEditor releases it before switching to a blank buffer. The root listens for extension changes to handle enabling and disabling ZimFold in place. Popup shortcuts read the native ZimFoldPageViewExtension accelerator paths. A MODE_SHARED preview skips this integration.

## Position and lifetime

All popovers are attached to the original PageView. The source TextView translates its link coordinates into that common coordinate system. The first level opens above or below the link. Subsequent levels use space beside their parent when available and a partially overlapping layout otherwise. GTK constrains the result to the window. No polling, separate top-level windows or global mouse hooks are used.

HoverController handles IDLE, HOVER_PENDING, PREVIEW, EDITING and CLOSING for one level. Visible descendants keep their ancestors alive. Crossing into a child cancels pending ancestor dismissals. A closed child rechecks whether the parent needs a dismissal timer. Replacing a preview cancels its pending child before reusing its editor. Pinning protects a branch from ordinary pointer and focus dismissal. The user can explicitly close a pinned branch.

## Page identity and saving

The resolver uses Zim's HRef and notebook index, with the immediate source page as the base for relative links. Nested targets are compared with the ancestor pages and the main page via Page.isequal(). A cycle produces a return action rather than another cursor on the same buffer. Existing window previews use read-only shared mode with mark preservation.

An explicit branch close requests child closure before saving or detaching the parent. A failed write blocks normal dismissal at that level and keeps its ancestors. This is a sequence of Zim saves. It does not roll back successful saves. Zim controls autosave and concurrent source changes. The plugin checks pending saves before forwarding a reload shortcut. Forced shutdown attempts recovery through a separately serialized copy.

## Templates and insertion

When a resolved link has no content or source file, an editable PageView loads the notebook template. The session tracks the New page badge until a stored-page signal for that exact page arrives. Closing an untouched editor does not force a write. An explicit Ctrl+S uses Zim’s normal save action. Read-only and shared targets never expose insertion.

Each menu captures its target before GTK shows it. The session checks identity, mode and visibility at dispatch and protects the editor against dismissal during a nested dialog loop. The editor’s native methods handle ordinary insertions and formatting. Object entries come from PluginManager.insertedobjects. Their factories receive the preview’s notebook and page. The plugin checks the target and object type again after the factory returns, skips cancelled models and delegates object insertion to PageView. Attachment writes and page saves are separate operations managed by Zim.

## Shortcut routing

The root tracks Gtk.AccelMap changes and the inserted-object registry. A lazily built map contains action names, with no bound callbacks into another editor. Zim 0.77.2 uses NotebookView for the main editor, PageView for a secondary editor and inserted_objects for plugin objects. Explicit NotebookView changes take precedence, including cleared bindings. PageView-specific changes can override the standard defaults. A registered object binding takes priority over a conflicting editor default. The plugin never writes accelerator preferences.

The window key handler finds the focused preview and resolves the action on that preview. Registered object shortcuts take the same guarded insertion path as the local Insert menu. Popovers displaying read-only or shared content block object insertion. Shortcut labels are visual hints without extra accelerator registration. Detached windows receive the same object bindings in their own editor. Other windows keep their normal dispatch.

## Detached notes

Detaching saves and closes the selected branch before constructing a native PageWindow. This gives it its own focus and editor lifecycle, with the original notebook, navigation and cursor offset. A rejected save keeps the branch open. The plugin tracks secondary editors through its existing PageView extension and explicitly unregisters destroyed sessions. The separate window guards ordinary delete events against failed saves. It also flushes on the owning notebook's close signal, with a best-effort recovery copy on failure. The detached note's text is still stored by Zim.

## In-place navigation

The listener attached to a preview’s text view owns the Ctrl+hover timer. It checks the source target, pointer location and active state before asking its parent to follow an internal link. The timer is cancelled by Ctrl release, link exit, an intervening shortcut, pointer interaction or teardown. A normal hover still goes through the nested preview controller.

An in-place visit resolves from the displayed page. Back and Forward resolve saved absolute names and anchors. Each history keeps a maximum of 50 visits with integer cursor offsets and no references to Zim buffers or pages. The original host link stays associated with the existing controller. Descendants close and pending edits save before the visit index changes. The footer updates alongside the content without presenting another popover. Closing clears the history. This does not change Zim’s notebook navigation stack.

## Maintenance

The plugin uses Zim 0.77.2 internals, including PageView._buffer_signals, _readonly_set and _save_page_handler, and the SignalEmitter handler layout in compat.py. Recheck them when upgrading Zim. A hidden preview retains its PageView to reuse its native focus hook. The native PageView retains recent undo buffers, so additional preview levels use additional memory. Test for growth over time as well as instantaneous editor counts.
