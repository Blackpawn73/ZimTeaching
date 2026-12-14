# Zim Teaching Plugins

Turn a Zim Desktop Wiki notebook into an interactive lecture. Start with a question, unfold a worked example and hover over a link to revisit the underlying physics. The same notes remain editable between classes.

**[Download HoverEdit 0.11.3](https://github.com/Blackpawn73/ZimTeaching/releases/download/v0.1.0-beta.2/HoverEdit-0.11.3-plugin-only.zip) · [All beta downloads](https://github.com/Blackpawn73/ZimTeaching/releases/tag/v0.1.0-beta.2) · [Installation](#installation) · [Try a lesson](#try-a-lesson) · [Report a problem](https://github.com/Blackpawn73/ZimTeaching/issues)**

[<img src="docs/ZimTeaching-demo.gif" alt="ZimTeaching demo showing a Zim note becoming a slide, nested previews, a folded derivation and the answer to a shot-noise question" width="640">](docs/ZimTeaching-demo.gif)

[Open the 50-second demo](docs/ZimTeaching-demo.gif) · [View a still image](docs/compare.png)

| Plugin | Version | What it does |
|---|---|---|
| [HoverEdit](HoverEdit/README.md) | 0.11.3 | Edit linked notes and inline excerpts. Preview individual slides, PDF pages, images, tables and web articles. |
| [ZimFold](ZimFold/README.md) | 0.6.0 | Fold headings and nested lists, focus on a branch and navigate back with breadcrumbs. |
| [ZimSlides](ZimSlides/README.md) | 0.4.2 | Present a page with progressive reveals, six figure layouts, font controls and optional hover previews and folds. |

Each plugin works independently. Install the three together for the full teaching workflow. This is a community project independent of Zim Desktop Wiki.

## Rich previews in HoverEdit 0.11.3

Link a slide using `./photons.pptx#slide=2` or a PDF using `./lesson.pdf#page=2`. Hover over either link to show the answer without leaving your notes. Before class, use **Tools → Prepare presentation** to check links and load the previews you plan to use. Keep Zim open during the lecture.

| A linked PowerPoint slide | Checking a lecture before class |
|---|---|
| ![HoverEdit showing slide two and a worked shot noise calculation](docs/hoveredit-slide.png) | ![Preparation report with seven ready links and one deliberately missing PDF](docs/hoveredit-prepare.png) |

**Web privacy.** Hovering alone sends no web request. **Fetch preview**, refresh and preparation of selected web links send the URL, including its query, to the site. Up to three JPEG or PNG images may load. Wikipedia previews may also contact Wikimedia. The reader uses static HTML, skips scripts and reads the first 1 MiB of long pages. Avoid fetching private links or links with access tokens.

## Installation

This release is a **public beta**. The new HoverEdit previews and the upgrade from 0.9.5 were tested with Zim 0.76.3 on Linux, GTK 3 and X11. Windows, Wayland and projector feedback is welcome. Back up your notebook first. HoverEdit edits the linked page and some ZimFold commands move or renumber content.

1. Download [all three plugins](https://github.com/Blackpawn73/ZimTeaching/releases/download/v0.1.0-beta.2/ZimTeachingPlugins-0.1.0-beta.2.zip), [HoverEdit only](https://github.com/Blackpawn73/ZimTeaching/releases/download/v0.1.0-beta.2/HoverEdit-0.11.3-plugin-only.zip) or [another individual plugin](https://github.com/Blackpawn73/ZimTeaching/releases/tag/v0.1.0-beta.2). Extract the ZIP outside the plugin directory.
2. In Zim, open **Preferences → Plugins → Open plugins folder**. Save your work and quit Zim completely, including its tray process.
3. For an upgrade, move old plugin folders outside the plugins directory as a backup. Copy the extracted plugin folders directly into that directory. Check for `hoveredit/__init__.py`, `zimfold/__init__.py` or `zimslides/__init__.py`.
4. Restart Zim and enable the desired plugins in **Preferences → Plugins**. For font, colour and starting outline settings, choose **ZimSlides → Configure**.

To roll back, disable the plugins, quit Zim and restore the old folders. This does not undo notebook edits.

### Optional preview tools

- **PDF pages** need Poppler's `pdfinfo` and `pdftoppm`. On Windows, install a trusted Poppler build and add its `Library\bin` folder to PATH. Check both tools with `where.exe pdfinfo` and `where.exe pdftoppm`.
- **PowerPoint slides** also need [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/) with Impress. Install it in the standard location or put `soffice` on PATH. Only preview trusted decks. Conversion runs locally with your account privileges. Layouts can change and some decks show text only.
- **Web articles** need curl. On Windows, HoverEdit looks for the system `curl.exe`. No browser login is used.
- On Debian or Ubuntu, install the optional tools with `sudo apt install poppler-utils libreoffice-impress curl`. On macOS, install LibreOffice in Applications and make both Poppler tools available to Zim.

After installation, quit and restart Zim. Open **Tools → Prepare presentation** to check LibreOffice and Poppler detection. [HoverEdit documentation](HoverEdit/README.md) covers supported formats, limits and troubleshooting.

## Try a lesson

Extract [ZimTeachingDemos](https://github.com/Blackpawn73/ZimTeaching/releases/download/v0.1.0-beta.2/ZimTeachingDemos-0.1.0-beta.2.zip) outside your plugins folder.

1. Open **LectureLab/notebook.zim**. On Home, hover over **Jump to slide 2** and choose **Preview this file** for the example deck. Compare the slide with the linked PDF and measurements.
2. Run **Tools → Prepare presentation** and select the previews you want. The missing PDF is intentional. On **Web examples**, try **Fetch preview** for the illustrated Wikipedia lesson. Use **‹** and **›** to browse the pictures or click one to expand it.
3. For the slide layouts and folding examples, open **TeachingDemo/notebook.zim**.

- Open **Typography** and press **Shift+F5**. Click one fold arrow or press **O** to open all. Hover over *shot noise*, then press **Space** for the calculation.
- Open **Figures** to compare exposures and see each layout. Press **T** to jump to a slide and **R** to return. **H** hides the controls. **Esc** dismisses a preview or exits the show.
- Open **HeadingDemo/notebook.zim** separately to try editing a linked excerpt. For a folding example, open **Demo/notebook.zim** and select **Zoom**.

The following plain lines work in a Zim page. Place the cursor inside the slide and press **Shift+F5**.

```text
SCHEME: Grey
HEADING FONT: Serif, 34
SUBTITLE FONT: Sans, 20
BODY FONT: Sans, 22
OUTLINE: Expanded

BEGIN SLIDE: Counting electrons
SUBTITLE: Assume Poisson arrivals.
A pixel collects 100 electrons on average. What is the RMS shot noise?
PAUSE
The square root of 100 gives 10 electrons RMS.
FOOTNOTE: This example ignores read noise and dark current.
END SLIDE
```

| Editing a linked excerpt | Focusing on a branch |
|---|---|
| ![HoverEdit inside a detector note](docs/inline.png) | ![ZimFold on a measurement example](docs/fold.png) |

During presentation, previews are read-only. Linked pages can expose other notebook content on screen. Use a separate teaching notebook if you keep confidential notes or solutions.

## Authorship and AI disclosure

**Project creator and maintainer** — [Padmakumar R. Rao](https://github.com/Blackpawn73)

Rao conceived ZimTeaching as an independent open-source project for interactive scientific teaching and knowledge management. He defined the requirements, guided design decisions, tested the plugins in Zim and reported bugs that shaped subsequent revisions. His [research at TU Delft](https://ei.tudelft.nl/People/bio.php?id=818) focuses on image sensors and semiconductor detectors.

**AI contribution** — OpenAI’s ChatGPT (Codex) wrote much of the plugin code, helped design the software architecture, diagnosed and fixed bugs, wrote and ran automated tests, and drafted documentation. Rao directed this iterative work and takes responsibility for the published software.

If you use ZimTeaching in a course or publication, you can [cite the software](CITATION.cff).

## Development and feedback

[Build and test instructions](CONTRIBUTING.md) cover local checks, packaging and releases. Include the Zim version, OS, enabled plugins, steps and expected result in a bug report. Remove names and notebook contents from screenshots or logs before sharing.

Licensed under [GPL-2.0-or-later](LICENSE). Original contributor notices are retained in the source files.
