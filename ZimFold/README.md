# ZimFold 0.6.0

Zoom into an editable section or list branch. Use the breadcrumb trail to move around the outline. Works with or without HoverEdit.

## Upgrade on Windows

1. Save your work, then open **Preferences → Plugins → Open plugins folder**. Leave File Explorer open and quit Zim completely, including its tray process.
2. Move the old **zimfold** folder out of the plugins folder for backup. Keep your **hoveredit** folder in place.
3. Extract **ZimFold-0.6.0-plugin-only.zip** and copy the entire **zimfold** folder into the plugins directory. Check for `plugins\zimfold\__init__.py`, with `branch.py`, `edit.py` and `zoom.py` alongside it.
4. Restart Zim and check that ZimFold is enabled and shows version 0.6.0. No notebook conversion is required. To roll back, quit Zim and replace the new folder with your backup.

## Moving and indenting branches

Put the cursor on a single list row or heading with no selection. Click in the editor first if using HoverEdit. These commands change the original page and are saved by Zim. Try them on a backed-up notebook or the **Branches** demo page first.

| Command | Keys |
| --- | --- |
| Move a list item with all its children | Ctrl+Up or Ctrl+Down |
| Move any branch, including a heading | Alt+Shift+Up or Alt+Shift+Down |
| Indent under the preceding sibling | Alt+Shift+Right |
| Outdent to the parent's level | Alt+Shift+Left |
| Repair a numbered or lettered sequence | Edit → Renumber Current List |
| Undo the complete edit, including renumbering | Ctrl+Z |

**Example.** Put the cursor on B. Mathematics and press Ctrl+Up. The row becomes A. Mathematics, General Notes becomes B, and Physics stays C. The Algebra and Calculus children remain with Mathematics and keep their own sequence.

- Use **Edit → Move Branch Up** or **Move Branch Down** for the same operation from the main menu. Zim's Line Sorter has its own Move Line commands. Use the ZimFold commands for whole branches.
- **Ctrl+Up/Down** takes priority on a writable list row with no selection. Turn off **Use Ctrl+Up and Ctrl+Down to move list branches** under Preferences → Plugins → ZimFold → Configure to restore the ordinary bindings. Alt+arrows still navigate pages. The Alt+Shift shortcuts can be reassigned under Preferences → Key bindings if Windows uses that combination for changing languages.
- Moves stay among siblings. The first sibling cannot move up or indent, and the last cannot move down. Outdenting a middle child places it after the parent's remaining children. The following siblings keep their original parent. Indenting into a collapsed parent opens it so the new child is visible.
- ZimFold renumbers numeric and single-letter sequences at the affected levels, preserving valid custom starts such as 9 or d. A new sublist under numbers starts at a, and one under letters starts at 1. An existing destination sequence supplies the style. A blank line or another bullet style can break a sequence. The move commands stop at transitions between numeric, alphabetic and unordered items. Checkboxes retain their state.
- The renumber command acts on the current sibling sequence. It uses the lowest numeric or same-case alphabetic label when the sequence is scrambled. It does not reorder the text. Alphabet progression follows Zim's single-letter convention.
- A heading move includes its content and all deeper headings up to the next heading of the same or a shallower level. Indent and outdent change the levels of nested headings together. No heading can become deeper than level 6. A section below a leading page title cannot be promoted over it.
- While zoomed, move children within the visible branch. Return to **Full page** to move the zoom root or cross its boundary. Ordinary paragraphs and multi-row selections are outside the branch commands. The commands use Zim's native rich-text and undo interfaces. Test custom object plugins on a copy before editing important notes.

## Branch zoom and breadcrumbs

Hold Ctrl and click a blue arrow, a heading or the text of a parent list item. The editor shows that branch and its contents. Ordinary clicks on arrows still toggle folds. Use the arrow for a line containing a link or checkbox. Only headings and list parents with content beneath them can be zoomed.

| Command | Default shortcut |
| --- | --- |
| Zoom into Branch | Ctrl+Right or Ctrl+Shift+F9 |
| Up One Branch | Ctrl+Left or Ctrl+Shift+F10 |
| Return to Full Page | Ctrl+Home or Ctrl+Shift+F11 |
| Show Entire Page Once | Ctrl+Alt+Home |

- **Ctrl+Right** zooms into the innermost foldable branch containing the cursor. **Ctrl+Left** moves up one level. At the top level, going up returns to the full page.
- These keys replace word movement when a branch navigation action is available. If no deeper branch is available, Ctrl+Right keeps its normal action. Ctrl+Left keeps its normal action on the full page. Ctrl+Shift+Arrow still selects text. To keep word navigation everywhere, untick **Use Ctrl+Right and Ctrl+Left for branch zoom** under **Preferences → Plugins → ZimFold → Configure**.
- The function-key shortcuts can be reassigned in Preferences → Key bindings. Ctrl+Shift+F9 on the current zoom root goes up one level.
- Click an ancestor in the breadcrumb bar to jump to it. In a narrow window, the ellipsis menu holds earlier ancestors. The up arrow moves one level towards the page title.
- The left and right buttons revisit up to 40 branch positions. A new jump replaces any forward path. **Full page** leaves zoom and clears branch history. Your usual Zim and HoverEdit Back commands still navigate pages.
- A folded branch opens temporarily while it is the zoom root. Collapse All, Expand All and Collapse List Branches affect descendants in the current view. Fold changes are saved according to your preferences.
- Zoom and branch history are temporary. Switching pages, closing the popup or disabling the plugin ends zoom. Native windows displaying the same buffer share its view state.
- You are editing the original page. Removing the active parent or turning it into a leaf ends zoom. Search can reveal a result outside the branch. Select All returns to the whole page. Use Full page before bulk edits. Backspace and Delete at hidden boundaries reveal the adjacent text on the first press.

**Demo.** Extract the source archive, open the Demo folder as a notebook and select the Zoom page. Ctrl+click **Shot noise**, then click **Noise sources** in the breadcrumb bar. Use the back arrow to return to **Shot noise**.

## Folding in HoverEdit popups

Enable both ZimFold 0.6.0 and HoverEdit 0.9.5. Hover over a page link. Blue buttons beside headings and parent list items work in the first popup and in nested popups. Clicking an arrow gives that editor focus. Hovering alone leaves keyboard focus where it was.

- Click in the popup before using keyboard commands. Ctrl+Shift+Space toggles the current branch, Ctrl+Shift+F7 collapses the current outline and Ctrl+Shift+F8 expands it. Zim's customized folding shortcuts apply too.
- Hover over a link inside the popup to nest a second preview. Hold Ctrl while hovering to follow the link in place. Use your Zim Back shortcut to return. Press Esc to close one level or Shift+Esc to close the chain.
- If Ctrl+E is assigned to Insert Equation, it targets the focused writable popup. Folding has no effect on existing key assignments.
- ZimFold reuses the saved layout for that page in popups, the main window and detached windows. Turn off remembering in ZimFold's configuration if you prefer temporary folds.
- A regular read-only preview can fold. If another Zim window already owns the same page buffer, its shared read-only preview has no separate folding controls. This protects that window's selection and visibility settings.
- Both plugins still work independently. With just one enabled, folding inside popups is unavailable.

## Remembering folds

This is on by default. Try folding **Illumination** and then **Camera setup** on the sample **Lists** page. Quit Zim completely and open the notebook again. **Camera setup** should be folded. Open it and **Illumination** should still be folded.

- **Reset this page** by returning to Full page and pressing Ctrl+Shift+F8. This expands everything and clears the saved folds for that page when remembering is enabled.
- **Opt out** under Preferences → Plugins → ZimFold → Configure. Untick **Remember folds across page changes and restarts**. The setting affects future saves and page openings. It leaves earlier records in place. Turn it back on and reopen a page to use those records.
- Fold state is local to this user profile. The cache uses a hashed notebook path and page name. Renaming a page or moving a notebook can start a fresh view. Moving between computers does not automatically transfer this state.
- The plugin matches each heading or list parent using its label, level and ancestors. Inserting a paragraph above it is fine. Renaming, renumbering or moving it under a different parent can leave it expanded. If duplicate names have different contents, the plugin checks their contents. Indistinguishable duplicates stay open after the page changes.
- With Zim's default Windows paths, local fold records live in `%APPDATA%\zim\cache\zimfold\v1`. A custom XDG_CACHE_HOME overrides the cache root. To reset every notebook, quit Zim and remove only the **zimfold** cache folder. This is separate from the plugin directory.
- Records contain hashes and positions, with no plain-text note content. Updates are grouped for about half a second and flushed on leaving the last view. If the cache is unavailable the current page can still fold. Clearing it loses the saved layout. If separate processes change the same page, the last successful write wins.

## Using the outline

A blue downward chevron means the branch is open. A right-facing chevron means it is folded. Click the checkbox itself to change the task status.

- Each list branch includes consecutive, more deeply indented list items. An item at the same or shallower level, a blank line or a paragraph ends it. Wrapped text stays with its item.
- Only a parent list item gets an arrow. Flat lists, plain text with spaces and individual tasks without children have no list arrows.
- A heading controls all text up to the next heading at the same or a higher level. A heading needs at least one line beneath it. Use a Zim heading style.
- Fold **Illumination** in the sample, then fold and reopen **Camera setup**. The **Illumination** children stay folded.

| View menu command | Windows shortcut |
| --- | --- |
| Toggle Section Fold | Ctrl+Shift+Space |
| Collapse List Branches | Assign one in Preferences → Key bindings |
| Collapse All Sections | Ctrl+Shift+F7 |
| Expand All Sections | Ctrl+Shift+F8 |

Toggle acts on the innermost foldable branch containing the cursor. Collapse List Branches preserves existing heading states. Collapse All keeps the leading page title expanded when it contains other foldable branches. Expand All shows everything.

## If arrows are missing

Confirm that **View → Collapse List Branches** is present and check the version in Preferences. If the command is missing, check the plugin folder depth and restart Zim fully. If the command works but the buttons are absent beside a parent bullet with an indented child, record the Zim version from Help → About, the Windows display scale and a screenshot including the left edge of the editor. The keyboard commands work independently of the button graphics.

## Editing and scope

- Two native windows sharing a buffer also share folds. No fold markers are added to notebook files.
- Find, moving the cursor into hidden text and selecting across it can reopen sections. Those changes are remembered too. Folding a section containing the cursor moves it to the parent line.
- The first Delete at the end of a folded parent or Backspace from the start of the next visible line reveals hidden content. Normal editing resumes after that. Expand everything before bulk replacements or third-party editing commands. A fold gives no write protection.
- Try a backed-up notebook first. The graphical controls from 0.2.0 are unchanged. Version 0.6.0 has been tested on Linux only.

## Changes in 0.5.4

**Full page** now brings back the title, date and any other lines above the zoomed branch on short pages. GTK could keep the old first visible line anchored even when scrolling was disabled. ZimFold now checks the actual position of the text before placing the blue arrows. The fix applies to HoverEdit popups and the main editor.

To verify, open a short page with two parent bullets in a popup. Zoom into the first one and click **Full page**. The title, the text above the first bullet and the second branch should reappear. Existing folds keep their state. You can go directly from 0.5.2 or 0.5.3 to this build.

## Included from 0.5.3

- Home and Alt+Home go to the top of the configured Home page even when Zim restores a previously saved position inside a list. This overrides the saved cursor for that command. Opening a page through other links is unchanged.
- Ctrl+Home and Full page rebuild ZimFold visibility even when the breadcrumb is already gone. They retain intentional folds.
- If the editor still looks stuck, open **View → ZimFold View Status** before using recovery. It displays versions, line numbers, fold counts and scroll information. The dialog excludes note contents, titles and file paths. No report is sent automatically.
- **View → Show Entire Page Once** or **Ctrl+Alt+Home** exits zoom and temporarily expands every fold in the current editor. Reopen the page to restore saved folds. Changing folds manually after recovery saves the new arrangement as usual. In HoverEdit, click inside the popup before using the shortcut.

## Changes in 0.5.2

- **Full page** and **Ctrl+Home** leave branch zoom and put both the cursor and the view at the start of the current page. In a focused HoverEdit popup these commands stay inside the linked page. Saved folds remain in place.
- Clicking a page title that covers the whole page now leaves zoom. Repeated **Ctrl+Left** also exits when it reaches that title. Other headings still select just their own section.
- The Zim **Home** button and **Alt+Home** now leave zoom when the notebook's Home page is already open. From other pages they retain Zim's usual navigation to the configured Home page. A plain **Home** key keeps its normal editing function.
- Searching for a match outside the branch still scrolls to the match.

## Changes in 0.5.1

- Press Enter at the end of a zoomed branch to keep editing it. The boundary follows the inserted lines and the breadcrumb stays visible while the branch remains valid.
- Click the blank space below a zoomed branch to put the cursor at the end of its last visible line. Pressing Down or Right at that point keeps the cursor there.
- Editing text no longer rebuilds the invisible regions when their boundaries already match.
- Use Ctrl+Right and Ctrl+Left in the main editor and in a focused HoverEdit 0.6 popup.

GPL-2.0-or-later. See LICENSE.
