# Zim Teaching Plugins

Turn a Zim Desktop Wiki notebook into an interactive lecture. Start with a question, unfold a worked example and hover over a link to revisit the underlying physics. The same notes remain editable between classes.

**[Download the beta](https://github.com/Blackpawn73/ZimTeaching/releases) · [Installation](#installation) · [Try a lesson](#try-a-lesson) · [Report a problem](https://github.com/Blackpawn73/ZimTeaching/issues)**

[<img src="docs/ZimTeaching-demo.gif" alt="ZimTeaching demo showing a Zim note becoming a slide, nested previews, a folded derivation and the answer to a shot-noise question" width="640">](docs/ZimTeaching-demo.gif)

[Open the 50-second demo](docs/ZimTeaching-demo.gif) · [View a still image](docs/compare.png)

| Plugin | Version | What it does |
|---|---|---|
| [HoverEdit](HoverEdit/README.md) | 0.9.5 | Preview and edit a linked note, embed a live excerpt or link to a stable block. |
| [ZimFold](ZimFold/README.md) | 0.6.0 | Fold headings and nested lists, focus on a branch and navigate back with breadcrumbs. |
| [ZimSlides](ZimSlides/README.md) | 0.4.2 | Present a page with progressive reveals, six figure layouts, font controls and optional hover previews and folds. |

Each plugin works independently. Install the three together for the full teaching workflow. This is a community project independent of Zim Desktop Wiki.

## Installation

The first collection is a **beta**. Integration checks used Zim 0.76.3 and 0.77.2 on Linux with GTK 3 and X11. The packaged builds still need Windows, Wayland and projector testing. Back up your notebook first. HoverEdit writes to the original linked page, and some ZimFold commands move or renumber content.

1. From [Releases](https://github.com/Blackpawn73/ZimTeaching/releases), get the **ZimTeachingPlugins** ZIP for all three or an individual **plugin-only** ZIP. The demos have their own ZIP.
2. In Zim, open **Preferences → Plugins → Open plugins folder**. Save your work and quit Zim completely, including its tray process.
3. For an upgrade, move old plugin folders outside the plugins directory as a backup. Extract the selected ZIP and copy the folders directly into that directory. Check for `hoveredit/__init__.py`, `zimfold/__init__.py` or `zimslides/__init__.py`.
4. Restart Zim and enable the desired plugins in **Preferences → Plugins**. For font, colour and starting outline settings, choose **ZimSlides → Configure**.

To roll back, disable the plugins, quit Zim and restore the old folders. This does not undo notebook edits.

## Try a lesson

Extract **ZimTeachingDemos** outside your plugins folder. Open **TeachingDemo/notebook.zim** in Zim.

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
