# ZimSlides 0.4.2

Present a lesson from a Zim Desktop Wiki page. Hover over a concept to explain it, then return to the same slide and reveal the next step. This experimental build targets Zim 0.76.3 and 0.77.2 with GTK 3.

## Installation

1. Save your notebook. Use Preferences → Plugins to locate the Zim plugins directory. Quit Zim completely, including its tray process.
2. Extract the plugin ZIP. Copy the **zimslides** folder beside **hoveredit**. Check that the file **plugins/zimslides/__init__.py** exists. Keep HoverEdit and ZimFold in their existing folders.
3. Restart Zim and enable **ZimSlides**. Enable **HoverEdit 0.9.5** to explore links. Enable **ZimFold 0.6.0** for folding on the slide and focused heading previews. ZimSlides can present slides independently.
4. Extract the demo ZIP separately. Open **TeachingDemo/notebook.zim** in Zim. On **Typography** or **Figures**, place the cursor at the top and press **Shift+F5** or choose **View → Present Slides**.

## Fonts and opening outline

Use **Preferences → Plugins → ZimSlides → Configure**. Select a font family and point size separately for **Heading**, **Subtitle** and **Body**. The font list comes from the presenting computer. Start the show again after changing settings. All three colour schemes use these controls.

- **Heading** controls slide titles, including opening and closing titles. In-slide headings and subheadings use the same family with proportionally smaller sizes. Changing body size leaves the heading hierarchy alone.
- **Subtitle** controls the SUBTITLE line.
- **Body** controls ordinary text in all columns. Authors, figure captions and footnotes use its family with automatic sizing. Figures and saved equation bitmaps keep their own scaling.
- Set any size to **0** for its previous automatic sizing. Explicit sizes are in slide points and scale with the window using a 960 × 540 pt reference slide. For example, 22 pt is 44 pixels at 1920 × 1080 with default zoom. Long titles can shrink to fit. Oversized text may require scrolling or a smaller setting. The +, − and 0 keys still control temporary presentation zoom.
- Choose **Expanded** (default) or **Collapsed** under **Start outlines**. With ZimFold enabled, Collapsed shows the foldable headings and parent list items on the first step of each slide. Introductory text outside a branch stays visible. Open one branch with its arrow or press **O** for all. A new PAUSE step opens expanded so a solution can be read. Revisiting a step restores the last folds, including a manual Expand all. Without ZimFold the material stays expanded.

### Override one lecture

Place any of these lines above the first slide, on separate plain lines. The **Typography** page in the demo is a working example.

```text
SCHEME: Grey
HEADING FONT: Serif, 34
SUBTITLE FONT: Sans, 20
BODY FONT: Sans, 22
OUTLINE: Collapsed
```

A font line accepts a family and an optional whole number from 0 to 96. For example, `HEADING FONT: Georgia` changes the family only. `BODY FONT: , 21` changes the size only. Keep the comma before the size. Unavailable font names fall back to Sans. For a portable lecture, Sans, Serif and Monospace are useful choices. Use `OUTLINE: Expanded` to override a collapsed global setting. Omit a setting to inherit the plugin preference. The settings apply to the entire lecture. To display the literal examples above the slides, format them as code.

## Slide colours

**Grey** is the default. Open **Preferences → Plugins → ZimSlides → Configure** to choose a scheme. Start the presentation again after changing the settings.

| Scheme | Titles and headings | Subtitle | Body, captions and footnotes |
|---|---|---|---|
| Grey | Dark grey small caps (#606060) | Black | Black |
| Classic | The navy and teal styles from 0.4.0 | Teal | Blue-grey |
| Custom | Heading colour picker and small caps checkbox | Subtitle colour picker | Text colour picker |

Grey and Custom use white backgrounds. Choose Custom to use the three colour pickers. Its initial colours match Grey. Hover links stay underlined. Figures, equation images, highlights and fold icons keep their own colours.

For a single lecture, put one plain line such as `SCHEME: Classic` above the first slide. The options are Grey, Classic and Custom. Remove the line to use the global preference again. Custom uses the colours configured on the presenting computer. If you have an older note with a literal SCHEME: line above its slides, format that line as code.

Small caps are a display setting. The source text retains its case. Lowercase letters in headings look like smaller capitals. Put case-sensitive symbols and units such as mW and nm in the subtitle or body, or choose Custom and disable small caps. Try the **Photons** page in the demo to see the title, subtitle, headings and linked text together.

## Figure layouts

Choose **Insert → Figure Slide…**. Select a layout, replace the selected title, then fill each blank line with an image or text. In the visual editor use **Insert → Image**. Keep the image on its own line. The whole template takes one Undo.

| Layout | Top | Bottom |
|---|---|---|
| Single figure | One full-size figure | — |
| Two across | Two side by side | — |
| One over one | One | One |
| Two over one | Two | One |
| One over two | One | Two |
| Four figures | Two | Two |

The body uses all the space between the slide header and footer. Two rows share that space equally. Each row has either one full-width cell or two equal columns. A cell can also hold normal Zim text, lists, equations, headings and hover links. For instance, use two micrographs above a single explanation, or one graph above two interpretations.

To type a layout yourself, put **COLUMN** on its own plain line to start the right column. **ROW** starts the bottom row back at the left. No separator is needed for a single figure. Each cell needs content. Standalone markers are case-insensitive. Use a code block to display them literally.

This example uses Zim wiki source syntax for the pictures. In Zim's visual editor insert the two actual attachments at those positions.

```text
BEGIN SLIDE: What changes with exposure time?
{{./short.png}}
CAPTION: Short exposure
COLUMN
{{./long.png}}
CAPTION: Four times longer
PAUSE
ROW
HEADING: Why do the stripes look cleaner?
The relative shot noise falls from 20% to 10% at the mean signal.
FOOTNOTE: Both pictures use the same scale after normalization.
END SLIDE
```

- A single unlinked image in a cell scales to fit without cropping or stretching. An ordinary slide with just one image gets the same treatment. The editor's saved image dimensions stay unchanged.
- Use one optional **CAPTION** per cell. Use **FOOTNOTE** for a slide-wide note. Text mixed with an image, linked pictures and equation objects use the regular scrolling Zim view.
- **PAUSE** reveals content in source order. The layout reserves space for later cells, so you can keep a comparison visible while discussing the answer. Press Left to hide the answer again.
- Use **O** to fold or expand headings across the slide with ZimFold enabled. HoverEdit works in either column. Long text scrolls within its own cell.

## Build a lecture

Start with **Insert → Title Slide**. Replace the selected title, fill in the subtitle and author, and use Zim's **Insert → Image** on its own blank line above END SLIDE. On the first step of a title or closing slide, the first standalone unlinked picture fills the right column, keeping its aspect ratio. Leave the picture out for a text-only layout.

Use **Insert → Slide** for content and **Insert → Closing Slide** to end. All templates are undoable. These are plain Zim lines, so you can also type them directly.

```text
BEGIN TITLE SLIDE: Counting photons
SUBTITLE: What sets the noise floor?
AUTHOR: Example lecturer

END SLIDE

BEGIN SLIDE: A pixel in the dark
HEADING: Photon arrivals
SUBHEADING: Shot noise
The RMS shot noise is the square root of the mean count.
HEADING: Read noise
Assume 3 electrons RMS. When do the noise terms match?
PAUSE
At a mean signal of 9 electrons.
FOOTNOTE: Independent shot and read noise add in variance.
END SLIDE

BEGIN CLOSING SLIDE: Thank you
SUBTITLE: Questions and discussion
What would change if the illumination fluctuated?
END SLIDE
```

- **TITLE**, **SUBTITLE** and **AUTHOR** are optional single-line fields before the first PAUSE. Give the title either on the opening marker or on a separate TITLE line. A title slide needs a title. A closing slide defaults to “Thank you”. The shorter forms BEGIN TITLE and BEGIN CLOSING also work. Always finish with END SLIDE.
- **HEADING** and **SUBHEADING** create two foldable levels inside the presentation. Ordinary Zim headings continue to work. Put text or a child branch beneath a heading to make it foldable.
- **FOOTNOTE** pins a short note beneath the body. Put it after PAUSE if it would otherwise give away an answer. Earlier footnotes remain visible within the same slide. The footer accepts up to three displayed lines.
- Use one plain line per field, including its value. Put links, rich text and equations in the slide body. The keyword lines are reserved inside slides. Use a code block to show literal examples.
- **T** opens the slide list. Type a slide number or title words, use the arrows and press Enter. **R** returns to the previous jump point including its step and fold state. Ordinary Next and Previous continue to move in deck order. The slide list appears on the projector. Avoid spoilers in titles.
- **H** hides the navigation controls without hiding the footnote or stopping hover. Press H again to restore the controls.

## Demo

Start on **Figures** for the six layouts. Press Space to reveal the explanation beneath the two images. Hover over the shot noise link, then press Escape to close the popup. Advance to slide two and press O to fold both columns. The images and plots are simulations generated by tests/demo_figures.py in the source package.

Open **Photons** to try a complete short lecture. Advance to slide two and hover over shot noise. Use O and the blue arrows to explore the two heading levels. Press Space to show the answer and its footnote. Press T, type 4, then Enter. Press R to return. End takes you to the closing slide. The opening picture is a simulation of photon counts from a point source, displayed on a logarithmic color scale, generated by tests/demo_counts.py in the source package.

## Fold headings during a presentation

Enable ZimFold 0.6.0. Open **Outline** in the demo notebook and press **Shift+F5**. Press **O** to show just the two headings. Open Photon arrivals with its blue arrow, ask the class to predict the noise, then open the nested example. Hover over the shot noise link to explore its source. Press Space to show the crossover calculation.

- Blue arrows appear beside headings with content and list items with children. Click one to fold or reopen its branch. **Ctrl+click** focuses one branch. The path above the text returns to the full slide.
- The **Outline** button or **O** collapses the slide. With any fold or focus active, **Expand all** or **O** opens everything in the current step. This never skips a PAUSE.
- Each reveal step keeps its own folds while the presentation is open. A new step starts expanded so a previously closed section cannot hide a new answer. Going back restores the earlier view. Changing text size or resizing the window preserves the folds.
- Use native Zim headings and indented lists. A title promoted from the first heading sits outside the folding area. To keep the first heading foldable, supply the title on the BEGIN SLIDE line. Plain bold text is not a heading.
- Closing the presentation discards these fold settings. The editor keeps its own folds. Without ZimFold, normal slide navigation still works. HoverEdit is optional for folding.

## A two-minute teaching exercise

Open **Lecture** for the original example. Ask the class whether a perfect detector has noise. Allow time for predictions. Hover over **shot noise**, then hover over **why variances add** in the popup. Use Esc twice to close the two previews. Press Space to show the answer. The next slide asks what happens when the exposure increases fourfold. The third slide shows a saved graph. Use B to blank the projector during a discussion.

## Writing slides

Choose **Insert → Slide** with the cursor on a blank line and no selection. Type over the selected title, then write on the next line. Alternatively, type the markers directly into the Zim editor, each on a separate plain line.

```text
BEGIN SLIDE: How noisy is a perfect detector?
A pixel collects 100 electrons on average.
Would every exposure produce the same signal?
PAUSE
No. The RMS fluctuation is 10 electrons.
END SLIDE
```

- **BEGIN SLIDE** also works alone. A first Zim heading in the body then becomes the slide title. With neither title nor heading the slide begins directly with its content. A title on a marker is plain text. Place interactive links in the slide body.
- **PAUSE** is optional and repeatable. Each new group needs content. Marker recognition ignores case. Formatted text, lists, links and verbatim examples do not serve as markers. Use markers at the left margin.
- Use Zim's normal bold, italics, highlights, lists, links and image tools. With HoverEdit, Ctrl+Shift+H followed by Enter inserts a native link. The demo link is shown in a wiki source file as `[[Noise Physics#shot-noise|shot noise]]`. In the visual editor use the link dialog or picker.
- Slide text comes from the current editor, including unsaved edits. Restart the presentation after editing a slide. A popup reads its source when opened. Existing HoverEdit inline reference lines can also display cards.
- The first-line heading or page name becomes the deck caption. Other text outside slide pairs stays off the slide body. **This is not a privacy boundary.** Following a link, showing a full page or exiting can expose notebook content, including answers and notes. Use a teaching notebook when projecting.
- Zim can autosave pending edits as the editor loses focus. ZimSlides has no separate save operation. Presenting and previewing use private read-only buffers. The open-source arrow in a preview exits the presentation and navigates to Zim.

## Controls

| Key | Action |
|---|---|
| Shift+F5 | Start on the slide containing the cursor, or the first slide if outside a slide |
| Space, Right, Page Down, Enter | Reveal the next group or advance |
| Left, Page Up, Backspace, Shift+Space | Reverse one step |
| Home / End | First step / final step |
| Esc | Close one popup, then exit when no popup remains |
| Shift+Esc | Close the popup chain, or exit if none is open |
| O | Toggle the current step between outline and expanded content when ZimFold is enabled |
| T | Find a slide by number or title |
| R | Return to the last jump point |
| H | Hide or restore the bottom navigation controls |
| B | Blank the screen or resume. Escape also resumes |
| + / − / 0 | Enlarge, reduce or reset the slide text and pictures |
| F11 | Switch between full screen and a window |
| Mouse wheel | Scroll a long slide or preview |

Hover follows HoverEdit preferences, including its delay, Ctrl requirement and nesting depth. Hold Ctrl while hovering within a preview to follow a link in place. Disable the Ctrl requirement for ordinary pointer hover. If HoverEdit is enabled after the show starts, restart the show.

## Limits

- Tested in Linux X11. Windows, Wayland, projector switching and high-DPI scaling need verification. Check the actual classroom display before teaching. Use F11 to move the window to the intended display, then F11 again.
- Text cells scroll independently. The opening and closing layouts can include a second column for a picture. Keep slides short. Long slides may require scrolling or smaller text, especially after revealing an answer. Keep field values concise. Long captions shrink to fit and can end in an ellipsis. Use up to three lines for titles and footnotes and two for subtitle and author.
- Saved local image and equation bitmaps display at presentation scale. Update stale equations in the original note before presenting. Missing images have a placeholder. Images above 32 megapixels are skipped. Tables use simplified rows and unsupported custom objects have placeholders.
- ZimSlides uses the internal HoverEdit 0.9.5 session API for read-only previews. A future HoverEdit upgrade may require a matching adapter. Without ZimFold, slide folds are unavailable and hovering a heading opens the linked page at that heading. Without HoverEdit, presentation and reveals remain available.
- This build has no PDF export or separate speaker display. Uninstall by disabling ZimSlides and removing its folder after closing Zim. The markers remain ordinary text in your notebook.

GPL-2.0-or-later. See LICENSE.
